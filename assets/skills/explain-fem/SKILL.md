---
name: explain-fem
description: Explain the finite element method from the governing equations, from strong form to weak form, shape functions, element matrices, assembly and convergence, with every step checked symbolically and a worked case whose answer is known.
---

# Explain FEM

Use when someone asks how or why the finite element method works, what a weak form or element matrix is, or whether a finite element code matches its math.

## Procedure

1. Ask for or infer the depth: intuition, engineer or researcher. Default to engineer.
2. If the problem is not yet written down, use `formulate-physics-problem` first so equations, units and boundary conditions are fixed.
3. Follow the eight parts of `references/explainer.md` in order: strong form, derivation, symbolic check, algorithm, assumptions and limits, worked reference case, map to code, common mistakes.
4. Run `python scripts/check_derivation.py` before presenting any derivation, and quote which checks passed. If you adapt the derivation to the person's problem, add a SymPy check for each new step in the same style.
5. Run `python scripts/reference_case.py` (or with `--spec SPEC.json` for the person's bar parameters) and quote the nodal error, the convergence rates and the contract results.
6. When explaining the person's own code, find each term of the weak form in the repository and cite file and line. Say plainly where the code and the math differ.
7. End with the common mistakes that apply to their case and the check that catches each one.

## Required Evidence

- The output of `scripts/check_derivation.py` with every check passed and every mutation detected.
- The reference case numbers: nodal error, energy-norm rate near 1, L2 rate near 2 for linear elements.
- Units and validity limits for every formula shown.
- File and line references for every claim about the person's code.

## Stop Conditions

Stop and ask when the boundary conditions, the sign convention for loads, or the trial and test spaces are ambiguous, or when a symbolic check fails.
