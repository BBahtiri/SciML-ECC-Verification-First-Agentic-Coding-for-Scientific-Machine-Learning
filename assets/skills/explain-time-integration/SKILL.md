---
name: explain-time-integration
description: Explain time integration for structural dynamics and transient physics, covering Newmark, central difference, stability limits, energy and period errors, with every step checked symbolically and an oscillator reference case.
---

# Explain Time Integration

Use when someone asks how a time-stepping scheme works, why a transient simulation or learned rollout blows up or drifts, or how to choose a time step.

## Procedure

1. Ask for or infer the depth: intuition, engineer or researcher. Default to engineer.
2. If the problem is not yet written down, use `formulate-physics-problem` first so the equation, units, initial conditions and contracts are fixed.
3. Follow the eight parts of `references/explainer.md` in order: strong form, derivation, symbolic check, algorithm, assumptions and limits, worked reference case, map to code, common mistakes.
4. Run `python scripts/check_derivation.py` before presenting any derivation, and quote which checks passed. For another scheme, derive its amplification matrix in the same style and check its determinant, spectral radius and energy behaviour.
5. Run `python scripts/reference_case.py` and quote the convergence rates, the energy drift, the stability results and the contract results.
6. When explaining the person's own code, find the predictor, corrector, effective matrix and time step choice in the repository and cite file and line. Say plainly where the code and the math differ.
7. For a learned surrogate that steps in time, apply the same checks to its rollout: energy drift, growth over long horizons and causality.

## Required Evidence

- The output of `scripts/check_derivation.py` with every check passed and every mutation detected.
- Convergence rates measured over the history, not only at the final time.
- The stability limit or the reason the scheme has none, with the `omega_max` estimate used.
- File and line references for every claim about the person's code.

## Stop Conditions

Stop and ask when the damping model, the time step rule or the scheme parameters are unknown, or when a symbolic check fails.
