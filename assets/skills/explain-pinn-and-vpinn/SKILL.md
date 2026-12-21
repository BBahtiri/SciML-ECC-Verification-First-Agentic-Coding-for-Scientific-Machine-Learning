---
name: explain-pinn-and-vpinn
description: Explain physics-informed neural networks and their variational form from the equations, covering strong and weak residuals, boundary handling, test functions and quadrature, with every step checked symbolically and a reference case with a manufactured solution.
---

# Explain PINN and VPINN

Use when someone asks how a PINN or VPINN loss is built, why a physics-informed model does not converge, or whether their residual code matches the governing equation.

## Procedure

1. Ask for or infer the depth: intuition, engineer or researcher. Default to engineer.
2. If the problem is not yet written down, use `formulate-physics-problem` first so equations, units, boundary conditions and contracts are fixed before any training.
3. Follow the eight parts of `references/explainer.md` in order: strong form, derivation, symbolic check, algorithm, assumptions and limits, worked reference case, map to code, common mistakes.
4. Run `python scripts/check_derivation.py` before presenting any derivation, and quote which checks passed. For the person's own equation, add a SymPy check of its residual against a manufactured solution in the same style.
5. Run `python scripts/reference_case.py` and quote the PINN and VPINN errors per basis size, the contract results and the detected mutations.
6. When explaining the person's own code, find the model output, derivative calls, residual, boundary handling and loss weights in the repository and cite file and line. Say plainly where the code and the math differ.
7. Recommend `add-manufactured-solution-test` for any residual that has no manufactured-solution test yet.

## Required Evidence

- The output of `scripts/check_derivation.py` with every check passed and every mutation detected.
- The reference case errors, which must fall as the basis grows.
- Units and scaling of every loss term.
- File and line references for every claim about the person's code.

## Stop Conditions

Stop and ask when the boundary conditions, the sign convention of the operator, or the test space are ambiguous, or when a symbolic check fails.
