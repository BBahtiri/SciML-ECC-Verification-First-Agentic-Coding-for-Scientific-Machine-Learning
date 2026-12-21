---
name: run-physics-audit
description: Run the physics contracts of a problem spec on a trained surrogate or solver without a reference solution, search the parameter ranges for inputs that violate them, and report each result beside the validation error.
---

# Run Physics Audit

Use before reporting any surrogate, PINN, operator or learned material law, and whenever a model is retrained, fine-tuned or deployed on new inputs.

## Required Inputs

A problem spec whose contracts carry probes (see `write-physics-contracts`), and access to the model's predictions.

## Procedure

1. Validate the spec with `.sciml-ecc/skills/formulate-physics-problem/scripts/validate_spec.py`. Stop on errors.
2. Write an adapter that exposes `predict(case)`, `respond(path)` or both, following `references/adapter.md`. Load the model once; convert units so the adapter speaks the spec's units.
3. Run `python scripts/selftest.py` once per environment. It proves each check catches its broken model while that model's validation error stays under 1%.
4. Run `python scripts/run_audit.py --spec SPEC.json --model ADAPTER.py`. Raise `--budget` for wide parameter ranges or many parameters.
5. For every failed contract, quote the worst parameters from the report, reproduce the failure with those inputs, and find the cause before retraining. A failure at inputs outside the training range still goes in the report, with that note.
6. Treat skipped contracts as open: run the reference-based ones with `add-reference-comparison` or a solver, and give an executable probe to any contract that has none.
7. Report contract results next to the validation error, never folded into it. A model with a low error and a failed contract is not ready.

## Required Evidence

- The self-test result: every correct model passes, every seeded defect is caught.
- The audit report: status, worst violation, tolerance and worst parameters for every contract, and the reason for every skip.
- The validation error on the same model, reported separately.

## Stop Conditions

Stop when a contract errors (an argument or a model output is missing), when the adapter cannot reproduce the training units, or when a failure cannot be reproduced at the reported worst parameters.

See `references/checks.md` for every check, its arguments and its limits.
