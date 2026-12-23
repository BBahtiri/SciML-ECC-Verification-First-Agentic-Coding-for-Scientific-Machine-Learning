---
name: audit-test-suite
description: Find out which mistakes in the physics a test suite would notice. Puts one mistake at a time into a copy of the code, such as a wrong sign in the diffusion, swapped boundary types, a missing source, one time step too few or a viscosity in the wrong unit, and lists the ones that change the results while all tests pass. Use after writing tests for a solver, residual, loss or material law, before trusting tests that an agent wrote, and when a bug got past green tests.
---

# Audit Test Suite

Green tests say nothing about the mistakes they cannot see. The reference case has a correct solver and six test suites that all pass. The suite that only looks whether the solver runs notices 2 of 77 wrong versions of it. The one with an exact solution, two grids and both flow directions notices 75, and the last two change the results by less than 1%.

## Required Inputs

The files that compute the physics, a command that runs their tests, and about 100 times the duration of one test run, divided by the number of cores.

## Procedure

1. Choose the files, or single functions in them: residuals, fluxes, boundary conditions, time steps, material laws, losses. Leave out plotting and file handling. `python scripts/mutants.py FILE.py` lists the mistakes that the script can make on its own in Python code.
2. Choose the command for the tests. Take the fast ones that are meant to check these files, and stop at the first failure (`-x` in pytest). Compiled code has to be built in the same command.
3. Write a probe: a short program that runs the code once on a small problem and prints the results as JSON numbers. Print whole fields and every quantity you report. Take a problem without symmetry, and no coefficient that is 0 or 1. With a wave speed of 1, taking its square root changes nothing.
4. Add mistakes of your own that need the meaning of the code: a unit, a normal that points the other way, a slope used as a value. For C++, Fortran, Julia and other languages, all mistakes are your own. Ten good ones are enough.
5. Write the plan as in `references/plan-format.md` and run `python scripts/check_tests.py PLAN.json`. Try `--list` first, and `--sample 30` if a test run takes minutes.
6. Go through `silent` from the top. For each entry, ask which independent test would have failed, and write that one. The table "What to add" in the format file helps. Never copy the present output of the code into the test as the expected value: a mistake that is already there would become the reference.
7. Run it again until no issue is left. Accept a change only if it is really harmless, with the reason in the plan.
8. Keep the plan next to the tests, and repeat the audit when the solver or its tests change.

First try a tighter tolerance, then more tests. With a limit of 40% on the error, one and the same test notices 40 of the 77 wrong versions, with 10% it notices 57. Pin the error that the scheme really has, once its order of convergence is verified.

## Required Evidence

- The plan and the report, with the number of changes tried, noticed and accepted.
- For every test that was added, the change that it now notices.

## Stop Conditions

Stop when the tests fail or change their verdict on the unchanged code. Repair them first. Stop also when the tests write to a shared database, submit jobs or send anything: the script works on copies of the project, but it really runs the tests, many times.

## Limits

This judges the tests, not the code. Tests that share a wrong assumption with the code pass before and after. The script makes one small mistake at a time and does not know the ones that nobody has thought of. It does not replace a manufactured solution: use `add-manufactured-solution-test` for the strongest single test, then this skill to see what is still open.

Run `python scripts/reference_case.py` to see it work. It takes about 20 seconds on four cores. `--write FOLDER` writes the solver, the test suites and their plans, as a complete example.
