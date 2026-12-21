# Physics AI Layer

The physics AI layer adds five things to SciML-ECC: a router that picks the few skills a physics task needs, a problem spec that fixes equations, units and physics contracts before any model is trained, explainer skills that teach the math behind the methods with every step checked, an audit that runs the contracts against any model as a black box, and solver data with provenance and convergence checks.

## Install

```bash
sciml-ecc init --profile math-tutor --harness codex --yes
# or, for routing, specs, method choice, audit and uncertainty only
sciml-ecc install-profile physics-ai-core
# add solver sweeps and data checks
sciml-ecc install-profile solver-data
```

`math-tutor` and `solver-data` extend `physics-ai-core`, which extends `core`. `constitutive-modeling` and `multiphysics-fracture` also ship the audit skills.

## Skills

| Skill                       | What it does                                                                                        | Ships                                                                 |
| --------------------------- | --------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------- |
| `physics-ai-router`         | Decides yes or no for each installed skill and loads at most three                                  | Routing table of task signals, skills and profiles                    |
| `formulate-physics-problem` | Writes a problem spec with fields, units, boundary conditions, coupling and contracts               | JSON Schema, two example specs, `validate_spec.py`                    |
| `explain-fem`               | Strong form to weak form, shape functions, element matrices, assembly, convergence                  | Explainer, SymPy derivation check, pure-Python bar reference case     |
| `explain-pinn-and-vpinn`    | Strong and weak residual losses, boundary handling, test functions and quadrature                   | Explainer, SymPy derivation check, pure-Python Poisson reference case |
| `explain-time-integration`  | Newmark and central difference, amplification matrices, stability limits, energy and period errors  | Explainer, SymPy derivation check, pure-Python oscillator case        |
| `choose-physics-ai-method`  | Ranks direct solve, ROM, regression, PINN, VPINN, neural operator, graph network and FEM-ML hybrid  | Decision table, `choose_method.py`, eight reference scenarios         |
| `map-to-framework`          | Maps the method to FEniCSx, PhysicsNeMo, neuraloperator, DeepXDE, PyTorch, JAX or scikit-learn      | Checked versions and entry points, `check_environment.py`             |
| `write-physics-contracts`   | Turns physics expectations into executable probes in the spec                                       | Contract catalog with one probe per kind                              |
| `run-physics-audit`         | Runs every contract against a model through a three-function adapter and searches for violations    | Contract library, `run_audit.py`, self-test with 15 seeded defects    |
| `quantify-uncertainty`      | Split and normalised conformal intervals, coverage per regime, out-of-range flags                   | `uncertainty.py`, reference case with three misuses                   |
| `generate-solver-data`      | Latin hypercube, Halton or grid sweeps through a solver backend with provenance hashes              | `design.py`, `run_sweep.py`, bar and FEniCSx heat backends            |
| `verify-solver-data`        | Observed order, Richardson extrapolation and GCI; split leakage, duplicates and edits after a sweep | `check_convergence.py`, `check_dataset.py`, reference case            |

Skills can now ship `scripts/` and `references/` next to `SKILL.md`. The installer copies them into `.sciml-ecc/skills/<name>/`, and the catalog check fails when a `SKILL.md` cites a file that is not shipped.

## Problem Spec and Contracts

A problem spec (`references/problem-spec.schema.json` in `formulate-physics-problem`) records the physics family, dimension, domain, time dependence, fields with units, parameters, governing equations, boundary and initial conditions, coupling, dimensionless groups, data sources and quantities of interest.

Each physics contract states one property the model must satisfy, how it is checked, the metric and tolerance, and whether it needs a reference solution. Contracts are fixed before training or candidate search, and each names a broken model that should fail it, so the check is shown to bite. Contract kinds:

- boundary-condition, governing-equation, conservation, superposition, zero-input;
- symmetry, frame-invariance, causality, thermodynamic-admissibility, physical-bound;
- unit-consistency, coupling-consistency, resolution-convergence.

```bash
python .sciml-ecc/skills/formulate-physics-problem/scripts/validate_spec.py spec.json
```

Contracts can carry a `probe`: one of 14 executable checks with its arguments, and whether to search the parameter ranges for a violating input. `write-physics-contracts` lists a probe for every contract kind. Contracts that need a reference solution are skipped by the audit and checked against solver data instead.

## Physics Audit

`run-physics-audit` treats the model as a black box. An adapter file defines up to three functions: `predict(case)` for fields at points, `respond(path)` for material responses along a strain path, and `residual(case)` when the model exposes its own residual. The audit evaluates each probe at the nominal parameters, then searches the declared ranges for the worst violation.

```bash
python .sciml-ecc/skills/run-physics-audit/scripts/run_audit.py --spec spec.json --model adapter.py
python .sciml-ecc/skills/run-physics-audit/scripts/selftest.py
```

The self-test is the gate for the audit: 15 seeded defects, from a boundary offset to damage that heals on unloading, each have a validation error below 1%, so a plain error check passes them. The contracts catch all 15, one of them only through the parameter search, while every correct model passes. Each defect has a mutation case under `evals/cases`, which now holds 23 cases.

## Uncertainty and Solver Data

`quantify-uncertainty` gives intervals with a coverage guarantee from a calibration set the model never saw, checks the coverage per regime and gives no interval for inputs outside the training data. `generate-solver-data` runs sampling designs through a solver backend and writes each case with its solver settings and a provenance file with SHA-256 hashes; `verify-solver-data` checks the observed order of convergence and the grid convergence index, and rejects split leakage, near-duplicates, mixed solver settings and edits after the sweep. The FEniCSx backend needs `dolfinx` from conda-forge; the bar backend runs anywhere.

## Explainer Structure

Every explainer follows the same eight parts: strong form with units and validity limits, derivation, symbolic check, algorithm, assumptions and limits, worked reference case, map to the person's code, and common mistakes linked to the check that catches each one. Each part can be given at three depths: intuition, engineer and researcher.

```bash
python .sciml-ecc/skills/explain-fem/scripts/check_derivation.py
python .sciml-ecc/skills/explain-fem/scripts/reference_case.py --spec spec.json
```

The symbolic checks need SymPy; the spec validator needs `jsonschema`; the reference cases use the Python standard library only. Each script prints a JSON report and exits non-zero when a check fails or a seeded mistake goes undetected. `examples/physics-ai-explainers` and `examples/physics-audit` run all of them in CI.

## Next Phases

1. Foundations: router, problem spec, contracts and three explainers.
2. Physics audit, uncertainty, solver data, method choice and framework mapping (this release).
3. Multiphysics: thermo-mechanics, poro-mechanics, phase-field fracture and fluid-structure coupling.
4. A paired benchmark of agents with and without the skills.
5. Release and paper.
6. Optional: derivations and certificates checked in Lean 4.
