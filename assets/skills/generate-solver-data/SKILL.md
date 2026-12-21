---
name: generate-solver-data
description: Generate training data for a physics surrogate from a solver, FEniCSx first, with a sampling design, splits fixed before solving and a provenance record for every dataset.
---

# Generate Solver Data

Use when a surrogate, operator or PINN needs reference data from a numerical solver, or when an existing dataset has no record of how it was made.

## Procedure

1. Start from the problem spec of `formulate-physics-problem`; take the parameter names, units and ranges from it.
2. Write a sweep file and choose the design and split strategy with `references/sweep-design.md`. Fix the splits now, before any solve.
3. Run `python scripts/design.py SWEEP.json > cases.json` and check the split counts and ranges it prints.
4. Pick the backend: `fenicsx-heat-2d` (`scripts/backend_fenicsx.py`, needs dolfinx) for two-dimensional problems, `moose-bilayer` or `moose-consolidation` (from `run-moose-solver`, need MOOSE) for coupled problems, or `bar-1d` (`scripts/backend_bar.py`, pure Python) to test the pipeline anywhere. For another problem, add a backend with the same interface and a manufactured-solution mode.
5. Before the sweep, solve one representative case at three or more mesh sizes and run `verify-solver-data`'s convergence check. Pick the mesh from its GCI, not from runtime.
6. Run `python scripts/run_sweep.py --cases cases.json --backend NAME --elements N --out DATASET_DIR`.
7. Run `verify-solver-data`'s dataset check on the result, and commit the sweep file, the design and `provenance.json` with the code that uses them.

## Required Evidence

- The sweep file, the design, and the split counts.
- The mesh convergence result that justifies the mesh.
- `provenance.json` with backend version, git commit and data hashes, and a passing dataset check.

## Stop Conditions

Stop when the solver fails on any case (the provenance lists failures), when the convergence check fails at the chosen mesh, or when the parameter ranges in the sweep differ from the spec.
