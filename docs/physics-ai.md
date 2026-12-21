# Physics AI Layer

The physics AI layer adds six things to SciML-ECC: a router that picks the few skills a physics task needs, a problem spec that fixes equations, units and physics contracts before any model is trained, explainer skills that teach the math behind the methods with every step checked, an audit that runs the contracts against any model as a black box, solver data with provenance and convergence checks, and multiphysics coupling: coupled contracts, coupling schemes, multi-field and mesh graph surrogates, and MOOSE as a reference solver.

## Install

```bash
sciml-ecc init --profile math-tutor --harness codex --yes
# or, for routing, specs, method choice, audit and uncertainty only
sciml-ecc install-profile physics-ai-core
# add solver sweeps and data checks
sciml-ecc install-profile solver-data
# coupled problems
sciml-ecc install-profile thermo-mechanics
sciml-ecc install-profile poro-mechanics
```

`math-tutor`, `solver-data`, `thermo-mechanics` and `poro-mechanics` extend `physics-ai-core`, which extends `core`. `constitutive-modeling` and `multiphysics-fracture` also ship the audit skills, and `multiphysics-fracture` the coupling skills.

## Skills

| Skill                            | What it does                                                                                             | Ships                                                                   |
| -------------------------------- | -------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| `physics-ai-router`              | Decides yes or no for each installed skill and loads at most three                                       | Routing table of task signals, skills and profiles                      |
| `formulate-physics-problem`      | Writes a problem spec with fields, units, boundary conditions, coupling and contracts                    | JSON Schema, two example specs, `validate_spec.py`                      |
| `explain-fem`                    | Strong form to weak form, shape functions, element matrices, assembly, convergence                       | Explainer, SymPy derivation check, pure-Python bar reference case       |
| `explain-pinn-and-vpinn`         | Strong and weak residual losses, boundary handling, test functions and quadrature                        | Explainer, SymPy derivation check, pure-Python Poisson reference case   |
| `explain-time-integration`       | Newmark and central difference, amplification matrices, stability limits, energy and period errors       | Explainer, SymPy derivation check, pure-Python oscillator case          |
| `choose-physics-ai-method`       | Ranks direct solve, ROM, regression, PINN, VPINN, neural operator, graph network and FEM-ML hybrid       | Decision table, `choose_method.py`, eight reference scenarios           |
| `map-to-framework`               | Maps the method to FEniCSx, PhysicsNeMo, neuraloperator, DeepXDE, PyTorch, JAX or scikit-learn           | Checked versions and entry points, `check_environment.py`               |
| `write-physics-contracts`        | Turns physics expectations into executable probes in the spec                                            | Contract catalog with one probe per kind                                |
| `run-physics-audit`              | Runs every contract against a model through a three-function adapter and searches for violations         | Contract library, `run_audit.py`, self-test with 15 seeded defects      |
| `quantify-uncertainty`           | Split and normalised conformal intervals, coverage per regime, out-of-range flags                        | `uncertainty.py`, reference case with three misuses                     |
| `generate-solver-data`           | Latin hypercube, Halton or grid sweeps through a solver backend with provenance hashes                   | `design.py`, `run_sweep.py`, bar and FEniCSx heat backends              |
| `verify-solver-data`             | Observed order, Richardson extrapolation and GCI; split leakage, duplicates and edits after a sweep      | `check_convergence.py`, `check_dataset.py`, reference case              |
| `audit-multiphysics-coupling`    | Interface continuity, energy exchange balance, coupled balance laws, uncoupled and limit cases           | Three worked specs, coupled solvers, self-test with 10 coupling defects |
| `explain-multiphysics-coupling`  | Monolithic and split schemes, sweep stability, fixed-stress, energy-consistent coupling                  | Explainer, SymPy derivation check, consolidation reference case         |
| `implement-coupled-surrogate`    | One model for several fields: field scaling, dimensionless coupling terms, hard coupling                 | Reference case on a thermo-elastic bilayer with three planted mistakes  |
| `implement-mesh-graph-surrogate` | Graph networks on meshes: relative features, flux-form messages, stability gate, rollout checks          | Reference case on an irregular mesh with three planted mistakes         |
| `run-moose-solver`               | MOOSE inputs, runs and parsed output for the bilayer and consolidation; data backends and audit adapters | `moose_problems.py`, adapters, `check_moose.py`; skipped without MOOSE  |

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

Contracts can carry a `probe`: one of 17 executable checks with its arguments, and whether to search the parameter ranges for a violating input. `write-physics-contracts` lists a probe for every contract kind. Contracts that need a reference solution are skipped by the audit and checked against solver data instead.

## Physics Audit

`run-physics-audit` treats the model as a black box. An adapter file defines up to three functions: `predict(case)` for fields at points, `respond(path)` for material responses along a strain path, and `residual(case)` when the model exposes its own residual. The audit evaluates each probe at the nominal parameters, then searches the declared ranges for the worst violation.

```bash
python .sciml-ecc/skills/run-physics-audit/scripts/run_audit.py --spec spec.json --model adapter.py
python .sciml-ecc/skills/run-physics-audit/scripts/selftest.py
```

The self-test is the gate for the audit: 15 seeded defects, from a boundary offset to damage that heals on unloading, each have a validation error below 1%, so a plain error check passes them. The contracts catch all 15, one of them only through the parameter search, while every correct model passes. Each defect has a mutation case under `evals/cases`, which now holds 33 cases.

## Multiphysics Coupling

Coupled probes name several fields (`fields: ["u", "p"]`), take time derivatives in the parameter `t` (`p_t`, `u_xt`), and can hold parameters fixed for limits (`fix`). Three checks are new: `interface-continuity` with one-sided stencils on each side of an interface, `energy-balance` (work equals the change of stored energy plus dissipation, integrated in space and time), and `limit-value` for undrained, drained and first-peak limits. A model output with NaN or infinity now fails a contract instead of passing it.

`audit-multiphysics-coupling` ships the gate of this phase: a thermo-elastic bilayer, Terzaghi consolidation with compressible constituents and a phase-field bar under load, unload and reload pass all 40 contracts of their specs, and ten planted coupling defects (a smeared interface, a sign error in the Biot coupling, damage that heals, and more) are each caught. A finite difference consolidation solver and a finite element phase-field solver are checked against the exact solutions, and a drained split is shown to diverge once the coupling strength `alpha^2 M / Kv` exceeds one.

```bash
python .sciml-ecc/skills/audit-multiphysics-coupling/scripts/selftest.py
python .sciml-ecc/skills/run-moose-solver/scripts/check_moose.py --require
```

`run-moose-solver` writes MOOSE inputs from the specs (heat_transfer, solid_mechanics and porous_flow modules), parses the CSV output into the spec's coordinates, and plugs MOOSE into `generate-solver-data` (`--backend moose-bilayer`, `moose-consolidation`) and into `run_audit.py` through two adapters. MOOSE comes from INL's conda channel; without it every MOOSE test is skipped. Against the MOOSE 2026.12.14 package the bilayer temperatures match the exact solution to roundoff, displacement and stress to 0.1 percent with 50 cells, the column's pressure to 1.5 percent and its settlement to 0.8 percent, and every deciding contract passes; the run takes about six minutes. Declarative packs carry no scripts, so the MOOSE support ships as a built-in skill rather than a pack.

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
2. Physics audit, uncertainty, solver data, method choice and framework mapping.
3. Multiphysics: thermo-mechanics, poro-mechanics and phase-field fracture, coupling schemes, coupled and mesh graph surrogates, and MOOSE (this release). Fluid-structure coupling and phase-field fracture in MOOSE come later.
4. A paired benchmark of agents with and without the skills.
5. Release and paper.
6. Optional: derivations and certificates checked in Lean 4.
