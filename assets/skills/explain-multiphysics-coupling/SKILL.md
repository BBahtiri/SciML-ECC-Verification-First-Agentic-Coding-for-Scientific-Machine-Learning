---
name: explain-multiphysics-coupling
description: Explain how coupled physics are solved, covering monolithic and staggered schemes, fixed-point sweeps, split stability, the added-mass effect in fluid-structure coupling, relaxation, energy-consistent coupling and undrained and drained limits, with every step checked symbolically and consolidation and added-mass reference cases.
---

# Explain Multiphysics Coupling

Use when someone asks how a coupled problem is solved, why a staggered or split solver diverges or needs many sweeps, why a partitioned fluid-structure solver fails for a light structure in a dense fluid, which coupling scheme or relaxation to choose, or what a coupled surrogate has to get right.

## Procedure

1. Ask for or infer the depth: intuition, engineer or researcher. Default to engineer.
2. If the problem is not yet written down, use `formulate-physics-problem` first so the fields, coupling terms, units and contracts are fixed.
3. Follow the eight parts of `references/explainer.md` in order: strong form, derivation, symbolic check, algorithm, assumptions and limits, worked reference case, map to code, common mistakes. For fluid-structure coupling, add its second model problem, the added-mass effect.
4. Run `python scripts/check_derivation.py` before presenting any derivation, and quote which checks passed. For another coupled problem, derive the sweep factor of one mode in the same style and check when it stays below one.
5. Run `python scripts/reference_case.py` and quote the convergence rate, the sweep counts, the measured and predicted contraction factors, the energy balance and the contract results. For fluid-structure coupling, also run `python scripts/added_mass_case.py` and quote the measured and predicted sweep factors `-m_a / (m_s + beta dt^2 k)`, the sweep counts with and without relaxation, and the explicit staggering result.
6. State the coupling strength of the person's problem (for poro-mechanics `alpha^2 M / Kv`, for fluid-structure the added-mass ratio `m_a / m_s`) and what it means for their scheme.
7. When explaining the person's own code, find the order of the solves, the coupling terms, the stabilisation and the sweep tolerance, and cite file and line. Say plainly where the code and the math differ.
8. For a coupled surrogate, hand over to `audit-multiphysics-coupling` for the interface, energy and limit contracts.

## Required Evidence

- The output of `scripts/check_derivation.py` with all 16 checks passed and all 6 mutations detected.
- The coupling strength and the stability condition of the scheme in use, with the sweep count per step.
- The energy balance of a run: work, stored energy, dissipation and the remainder.
- File and line references for every claim about the person's code.

## Stop Conditions

Stop and ask when the coupling terms, the storage law or the order of the solves are unknown, or when a symbolic check fails.
