---
name: run-moose-solver
description: Run the MOOSE multiphysics framework on coupled reference problems (thermo-elastic bilayer, Biot consolidation, a pressure wave from a fluid into an elastic bar, phase-field fracture of a bar) as a checked solver for training data and audits, with generated input files, parsed CSV output, adapters and backends; every test skips cleanly without MOOSE.
---

# Run MOOSE Solver

Use when a coupled surrogate needs data or a reference from a full multiphysics solver, or when a MOOSE model of the person's own should be checked against the coupling contracts.

## Required Inputs

A MOOSE executable with the heat_transfer, solid_mechanics, porous_flow, fsi and phase_field modules: the prebuilt `moose` conda package from INL (`conda config --add channels https://conda.software.inl.gov/public`, then `conda create -n moose moose`) provides `moose-opt`. Set `MOOSE_EXECUTABLE` or put `moose-opt` on the PATH.

## Procedure

1. Run `python scripts/check_moose.py --require` once per environment and MOOSE version (about 12 minutes; `--problems` runs a subset). It compares MOOSE with the exact solutions and audits all four problems on the contracts of `audit-multiphysics-coupling`. Stop if it fails.
2. For training data, use `generate-solver-data` with `--backend moose-bilayer`, `moose-consolidation`, `moose-acoustic` or `moose-phase-field`, after a mesh study with `verify-solver-data`'s `check_convergence.py --backend ...`.
3. For an audit with MOOSE as the model, or as the reference beside a surrogate, run `run_audit.py` with `scripts/adapter_bilayer.py`, `scripts/adapter_consolidation.py`, `scripts/adapter_acoustic.py` or `scripts/adapter_phase_field.py` and the matching spec in `audit-multiphysics-coupling/references/`.
4. For another coupled problem, add an input writer to `scripts/moose_problems.py` in the same style (`references/moose-inputs.md`): parameters from the spec, nodal outputs to CSV (value samplers for transient runs), and an exact or manufactured solution to compare with before any sweep. Then pass a representative run through `verify-solver-run`.
5. Record the MOOSE version from the report with every dataset and audit. The pack was checked end to end with the conda package `moose` 2026.12.14.

## Required Evidence

- The `check_moose.py` report: errors against the exact solutions within their limits and every deciding contract passed.
- The MOOSE version, the number of cells and the time steps of every run used.
- For a new problem, the comparison with its exact or manufactured solution.
- For phase-field fracture, that every load history stays below the bar's strength: past it the homogeneous bar bifurcates and the monolithic solve stops.

## Stop Conditions

Stop when MOOSE is missing a needed module, when a run fails or a step does not converge (the report quotes the end of MOOSE's log), or when the comparison with the exact solution fails. Fluid-structure coupling is covered for an acoustic fluid only; for a flowing fluid with a moving mesh, start from MOOSE's fsi examples and add an exact or manufactured solution first.
