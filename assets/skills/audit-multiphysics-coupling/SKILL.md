---
name: audit-multiphysics-coupling
description: Audit a coupled multiphysics surrogate or solver (thermo-mechanics, poro-mechanics, phase-field fracture, fluid-structure interaction) for interface continuity, energy exchange balance, coupled balance laws and uncoupled limits, with four worked reference problems and fifteen planted coupling defects.
---

# Audit Multiphysics Coupling

Use before reporting any coupled model, learned or hand-written, and whenever a coupling term, a split scheme or an interface treatment changes. Single-field accuracy does not show that the fields talk to each other correctly.

## Required Inputs

A problem spec with a `coupling` section (see `formulate-physics-problem`) and an adapter that returns every coupled field from one `predict(case)` (the adapter format of `run-physics-audit`).

## Procedure

1. Run `python scripts/selftest.py` once per environment (about a minute). It proves the coupling checks on four exact reference problems and catches fifteen planted coupling defects.
2. Write the coupling contracts with `references/coupling-checks.md`: for each coupling direction, at least an interface or mixed-field balance, an energy balance or dissipation inequality, and the uncoupled and limit cases. Start from the closest worked spec in `references/` (`thermoelastic-bilayer.json`, `terzaghi-consolidation.json`, `phase-field-bar.json`, `acoustic-elastic-bar.json`).
3. Validate the spec with `.sciml-ecc/skills/formulate-physics-problem/scripts/validate_spec.py`, then run the audit with `.sciml-ecc/skills/run-physics-audit/scripts/run_audit.py --spec SPEC.json --model ADAPTER.py`.
4. Audit a discrete solver differently from a smooth surrogate: compare it with an exact or manufactured solution and with `resolution-convergence`, and pass its own residual through `adapter-residual`. Pointwise derivatives of its interpolant measure the interpolant.
5. For a split (staggered) scheme, report the coupling strength (for poro-mechanics `alpha^2 M / Kv`, for fluid-structure the added-mass ratio `m_a / m_s`) and the split's stability condition; run the energy balance at the strongest coupling in the parameter ranges. `explain-multiphysics-coupling` derives the conditions.
6. For every failed contract, reproduce it at the reported worst parameters and name the coupling term at fault before retraining or re-tuning.

## Required Evidence

- The self-test result: 52 reference contracts passed, 15 of 15 defects caught, 8 of 8 solver checks.
- The audit report with every coupling contract, its worst violation and worst parameters, next to the per-field validation errors.
- The coupling strength and, for split schemes, the stability condition and the energy balance at the strongest coupling.

## Stop Conditions

Stop when an adapter cannot return all coupled fields from one call, when the energy terms (free energy, dissipation, external power) are unknown, or when an interface condition in the spec does not say which quantity is continuous.
