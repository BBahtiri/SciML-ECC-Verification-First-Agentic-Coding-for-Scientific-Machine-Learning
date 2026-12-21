---
name: write-physics-contracts
description: Write the physical requirements of a problem as machine-checkable contracts before any training, each with a tolerance, an executable probe and a deliberately broken model that must fail it.
---

# Write Physics Contracts

Use after the problem spec exists and before the first model is trained or the first candidate architecture is searched.

## Procedure

1. Read the problem spec from `formulate-physics-problem`. If none exists, write it first.
2. Choose contracts from `references/contract-catalog.md` whose statements are true for this problem. Keep at least one contract that needs no reference solution for every field the model predicts.
3. For each contract write the statement, the check method, the metric and a tolerance justified by the physics and the number format, and set `fixedBefore` to `training` or `candidate-search`.
4. Add a `probe` with a check from `.sciml-ecc/skills/run-physics-audit/references/checks.md`. If no check fits, keep the contract without a probe, mark how it will be checked, and say so in the report.
5. Name the broken model each contract must reject in `brokenModel`, then build it: copy the correct model or an analytical solution and add exactly that defect, small enough that its validation error stays under 1%.
6. Prove each contract bites: run `.sciml-ecc/skills/run-physics-audit/scripts/run_audit.py` on the broken model and confirm the contract fails, then on a correct model or analytical solution and confirm it passes.
7. Validate the spec with `validate_spec.py` and commit the contracts before training starts, so they cannot be tuned to the results.

## Required Evidence

- The contracts in the spec, each with a probe or a stated reason for having none.
- For each probe, one run where the broken model fails and one where a correct model passes.
- The commit or timestamp that shows the contracts predate training.

## Stop Conditions

Stop when a contract's statement is not true for the physics (for example superposition with nonzero prescribed values), when no correct model or analytical case is available to show a contract passes, or when a tolerance can only be justified by the results.
