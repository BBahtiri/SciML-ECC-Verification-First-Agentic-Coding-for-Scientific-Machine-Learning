---
name: choose-physics-ai-method
description: Choose between a direct solve, reduced-order model, regression surrogate, PINN, VPINN, neural operator, mesh graph network or FEM-ML hybrid from the data, geometry, query count and accuracy a physics task needs, with the reasons written down.
---

# Choose Physics AI Method

Use after `formulate-physics-problem` and before any architecture work, and whenever someone proposes a method because it is popular rather than because the task needs it.

## Procedure

1. Read the problem spec and answer the task fields in `references/decision-table.md`: equations known, material law known, query count, number of varying inputs, field inputs, field or scalar outputs, geometry, grid, data, inverse or forward, transient, accuracy target, regularity.
2. Write the answers as JSON and run `python scripts/choose_method.py --task TASK.json`. It ranks the methods and prints every rule that fired.
3. Check the top two candidates against the "Limits" section: compute budget, existing code and team experience are not in the rules.
4. If the direct solve ranks first, say so and stop: no surrogate is the cheapest correct answer.
5. Write the choice into the spec's `method` field with the reasons and the runner-up, and name the verification skills listed for the chosen method.
6. Hand over to `map-to-framework` to pick the library and its current API.
7. Run `python scripts/reference_case.py` after changing a rule; eight scenarios with an agreed best method must still rank first.

## Required Evidence

- The task fields with their values.
- The ranking with the rules that fired, the chosen method and the runner-up.
- The verification skills that the chosen method requires.

## Stop Conditions

Stop when the query count or accuracy target is unknown: the choice turns on them. Stop when the governing equations are disputed; settle the formulation first.
