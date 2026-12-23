# How the Physics AI Skills Fit Together

The physics AI skills have six parts: a router that picks the few skills a physics task needs, a problem spec that fixes equations, units and physics contracts before any model is trained, explainer skills that teach the math behind the methods with every step checked, an audit that runs the contracts against any model as a black box, solver data with provenance and convergence checks, and multiphysics coupling: coupled contracts, coupling schemes, fluid-structure interaction and the added-mass effect, multi-field and mesh graph surrogates, and MOOSE as a reference solver.

## Install

```bash
sciml-ecc init --profile math-tutor --harness codex --yes
# or, for routing, specs, method choice, audit and uncertainty only
sciml-ecc install-profile physics-ai-core
# add solver sweeps and data checks
sciml-ecc install-profile solver-data
# test speedup, accuracy and stability claims before publishing them
sciml-ecc install-profile claim-audit
# coupled problems
sciml-ecc install-profile thermo-mechanics
sciml-ecc install-profile poro-mechanics
sciml-ecc install-profile fluid-structure
```

`math-tutor`, `solver-data`, `thermo-mechanics`, `poro-mechanics` and `fluid-structure` extend `physics-ai-core`, which extends `core`. `constitutive-modeling` and `multiphysics-fracture` also ship the audit skills, and `multiphysics-fracture` the coupling skills and MOOSE.

## Skills

| Skill                            | What it does                                                                                                                                                                  | Ships                                                                                                       |
| -------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `physics-ai-router`              | Decides yes or no for each installed skill and loads at most three                                                                                                            | Routing table of task signals, skills and profiles                                                          |
| `formulate-physics-problem`      | Writes a problem spec with fields, units, boundary conditions, coupling and contracts                                                                                         | JSON Schema, two example specs, `validate_spec.py`                                                          |
| `explain-fem`                    | Strong form to weak form, shape functions, element matrices, assembly, convergence                                                                                            | Explainer, SymPy derivation check, pure-Python bar reference case                                           |
| `explain-pinn-and-vpinn`         | Strong and weak residual losses, boundary handling, test functions and quadrature                                                                                             | Explainer, SymPy derivation check, pure-Python Poisson reference case                                       |
| `explain-time-integration`       | Newmark and central difference, amplification matrices, stability limits, energy and period errors                                                                            | Explainer, SymPy derivation check, pure-Python oscillator case                                              |
| `choose-physics-ai-method`       | Ranks direct solve, ROM, regression, PINN, VPINN, neural operator, graph network and FEM-ML hybrid                                                                            | Decision table, `choose_method.py`, eight reference scenarios                                               |
| `map-to-framework`               | Maps the method to FEniCSx, PhysicsNeMo, neuraloperator, DeepXDE, PyTorch, JAX or scikit-learn                                                                                | Checked versions and entry points, `check_environment.py`                                                   |
| `write-physics-contracts`        | Turns physics expectations into executable probes in the spec                                                                                                                 | Contract catalog with one probe per kind                                                                    |
| `run-physics-audit`              | Runs every contract against a model through a three-function adapter and searches for violations                                                                              | Contract library, `run_audit.py`, self-test with 15 seeded defects                                          |
| `quantify-uncertainty`           | Split and normalised conformal intervals, coverage per regime, out-of-range flags                                                                                             | `uncertainty.py`, reference case with three misuses                                                         |
| `generate-solver-data`           | Latin hypercube, Halton or grid sweeps through a solver backend with provenance hashes                                                                                        | `design.py`, `run_sweep.py`, bar and FEniCSx heat backends                                                  |
| `verify-solver-data`             | Observed order, Richardson extrapolation and GCI; split leakage, duplicates and edits after a sweep                                                                           | `check_convergence.py`, `check_dataset.py`, reference case                                                  |
| `verify-solver-run`              | Eight gates between "the run finished" and "this is a result": inputs, convergence, balances, mesh error, reference                                                           | `check_run.py`, run format, reference case with seven planted mistakes                                      |
| `add-manufactured-solution-test` | Source terms and boundary data of a chosen exact solution, observed order of convergence                                                                                      | `manufacture.py`, `check_order.py`, reference case with six planted bugs                                    |
| `audit-test-suite`               | Which mistakes in the physics a test suite would notice: wrong signs, missing terms, swapped boundary types, wrong time levels and units, one at a time in a copy of the code | `check_tests.py`, `mutants.py`, plan format, reference case with six test suites and seven planted mistakes |
| `design-path-dependent-splits`   | Leakage between training and test trajectories: groups, windows, gaps, copies, scalers                                                                                        | `check_splits.py`, splits format, reference case with five planted mistakes                                 |
| `audit-speedup-claim`            | Speedup at matched accuracy against a strong baseline, break-even queries, limit from the runtime share                                                                       | `check_speedup.py`, claim format, reference case with five planted mistakes                                 |
| `audit-residual-claim`           | Residual per condition, ranking by error instead of residual, checked error bounds                                                                                            | `check_residual.py`, candidate format, reference case with four planted mistakes                            |
| `audit-rollout-stability`        | Error growth, blow-up, invariants, spectrum and persistence over long rollouts                                                                                                | `check_rollout.py`, rollout format, reference case with six planted mistakes                                |
| `audit-scheme-dependence`        | Whether a model learned the physics or the numerical error of its training solver; second scheme, finer step and grid                                                         | `check_scheme.py`, comparison format, reference case with five planted mistakes                             |
| `audit-fine-tuning`              | Whether fine-tuning a foundation model is worth it: what its pretraining does not cover, and the gain over persistence, a small model and the same network from scratch       | `check_fine_tuning.py`, study format, reference case with seven planted mistakes                            |
| `diagnose-training-collapse`     | Names the cause of a failed PINN training from measurements and the one change that removes it                                                                                | `triage.py`, measurement format with PyTorch and JAX code, reference case with seven failing networks       |
| `keep-claim-ledger`              | Recomputes every printed number from run records; left-out seeds, failed or edited runs, sweeps that did nothing                                                              | `record_run.py`, `check_ledger.py`, ledger format, reference case with eight planted mistakes               |
| `audit-multiphysics-coupling`    | Interface continuity, energy exchange balance, coupled balance laws, uncoupled and limit cases, fluid-structure waves                                                         | Four worked specs, coupled solvers, self-test with 15 coupling defects                                      |
| `explain-multiphysics-coupling`  | Monolithic and split schemes, sweep stability, fixed-stress, the added-mass effect, relaxation                                                                                | Explainer, SymPy derivation check, consolidation and added-mass reference cases                             |
| `implement-coupled-surrogate`    | One model for several fields: field scaling, dimensionless coupling terms, hard coupling                                                                                      | Reference case on a thermo-elastic bilayer with three planted mistakes                                      |
| `implement-mesh-graph-surrogate` | Graph networks on meshes: relative features, flux-form messages, stability gate, rollout checks                                                                               | Reference case on an irregular mesh with three planted mistakes                                             |
| `run-moose-solver`               | MOOSE inputs, runs and parsed output for four coupled problems; data backends and audit adapters                                                                              | `moose_problems.py`, adapters, `check_moose.py`; skipped without MOOSE                                      |

Skills can ship `scripts/` and `references/` next to `SKILL.md`. The installer copies them into `.sciml-ecc/skills/<name>/`, and the catalog check fails when a `SKILL.md` cites a file that is not shipped.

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

The self-test is the gate for the audit: 15 seeded defects, from a boundary offset to damage that heals on unloading, each have a validation error below 1%, so a plain error check passes them. The contracts catch all 15, one of them only through the parameter search, while every correct model passes. Each defect has a mutation case under `evals/cases`.

## Claim Audits

The physics audit asks whether a model respects the physics. The `claim-audit` profile asks whether a sentence about the model survives. Each of its five audits takes a small JSON file with your measurements, so it works with any framework, and answers with issues that carry a code and a fix.

```bash
sciml-ecc install-profile claim-audit
python .sciml-ecc/skills/audit-speedup-claim/scripts/check_speedup.py claim.json
python .sciml-ecc/skills/audit-residual-claim/scripts/check_residual.py candidates.json
python .sciml-ecc/skills/audit-rollout-stability/scripts/check_rollout.py rollouts.json
python .sciml-ecc/skills/audit-scheme-dependence/scripts/check_scheme.py comparison.json
python .sciml-ecc/skills/audit-fine-tuning/scripts/check_fine_tuning.py study.json
```

The reference cases show why each one exists:

- **Speedup:** a surrogate for heat conduction looks 827 times faster than a fine explicit Euler run, counted in arithmetic operations. Against Crank-Nicolson at the same error it is 2.2 times faster, and it repays its training after 93 queries.
- **Residual:** of three small models trained on a boundary-layer problem, the one with the lowest residual has twelve times the error of the best one, and ranking by residual reverses the whole order.
- **Rollout:** a learned stepper with the lower one-step error blows up after 176 steps, while the one with the higher one-step error stays stable.
- **Scheme:** a model trained on data of a coarse upwind solver agrees with that solver to eight digits and is 23% off the exact solution. The same model trained on converged data is off by 0.3%, and a test on a second upwind scheme ranks the two the wrong way round.
- **Fine-tuning:** a network pretrained on periodic data has a better average error than a small model, 0.46% against 2.8%, and a worse one on the cases with walls, 7.4% against 1.7%. A baseline from scratch that was stopped early makes pretraining look 11 times better; with equal steps 1.1 times are left.

Two more skills guard the way from a run to a sentence. `verify-solver-run` decides whether a finished simulation is a result: seven broken runs of a heated wall all end with exit code 0, and its gates catch each one. `keep-claim-ledger` marks every number in a report with its claim and recomputes it from the run records, so a dropped seed, an edited record or a sweep that never reached the code fails like a test.

```bash
python .sciml-ecc/skills/verify-solver-run/scripts/check_run.py run.json --log solver.log
python .sciml-ecc/skills/keep-claim-ledger/scripts/check_ledger.py ledger.json
```

## Are the Tests Good Enough?

`audit-test-suite` turns the question around. It copies the project, puts one mistake at a time into the copy, and runs the tests. The mistakes are the ones that people and agents make in physics code: a wrong sign, a missing source, the neighbour on the wrong side, a boundary condition of the wrong type, the state of the wrong time level. A probe measures how much each one changes the results, so the report starts with the largest error that nobody would notice.

```bash
python .sciml-ecc/skills/audit-test-suite/scripts/check_tests.py plan.json
```

In the reference case six test suites for the same correct solver pass. They notice between 2 and 75 of 77 wrong versions of it. The examples of this repository had such gaps too: in one of them nobody had tested the stress. The skill found them, and they are closed.

## When a PINN Does Not Train

`diagnose-training-collapse` measures before it changes anything: a known field in the residual code, the residual on fresh points, the gradient norm of every loss term from step 0 on, and the residual in time and per frequency. Its script names the first cause and the one change that removes it.

```bash
python .sciml-ecc/skills/diagnose-training-collapse/scripts/triage.py measurements.json
python .sciml-ecc/skills/diagnose-training-collapse/scripts/reference_case.py --table 8
```

The table trains seven failing networks with the proposed change, with four times the points and with four times the steps. More points, the usual first guess, help one of the seven.

## Multiphysics Coupling

Coupled probes name several fields (`fields: ["u", "p"]`), take time derivatives in the parameter `t` (`p_t`, `u_xt`), and can hold parameters fixed for limits (`fix`). Three checks are specific to coupling: `interface-continuity` with one-sided stencils on each side of an interface, `energy-balance` (work equals the change of stored energy plus dissipation, integrated in space and time), and `limit-value` for undrained, drained and first-peak limits. A model output with NaN or infinity fails a contract.

`audit-multiphysics-coupling` ships four coupled reference problems: a thermo-elastic bilayer, Terzaghi consolidation with compressible constituents, a phase-field bar under load, unload and reload, and a pressure pulse that crosses from an acoustic fluid into an elastic bar. All 52 contracts of their specs pass, and fifteen planted coupling defects (a smeared interface, a sign error in the Biot coupling, damage that heals, a fluid that sees the bar as a rigid wall, Young's modulus where the confined bar needs its P-wave modulus, and more) are each caught. A finite difference consolidation solver and finite element phase-field and fluid-structure solvers are checked against the exact solutions, and a drained split is shown to diverge once the coupling strength `alpha^2 M / Kv` exceeds one.

The fluid-structure problem has an exact solution by wave tracing: at the nominal impedances the bar receives `-4/3` of the pulse and the fluid gets `1/3` back. Its contracts check the interface traction (`sigma = -p`) and kinematics (`p_x = -rho_f u_tt`), the arrival times, the transmitted and reflected amplitudes, the matched-impedance limit, linearity and the energy flux through the interface. `explain-multiphysics-coupling` adds the added-mass effect: a Dirichlet-Neumann split's sweeps grow by `-m_a / (m_s + beta dt^2 k)` each, so a light structure in a dense fluid diverges, and a smaller time step makes it worse (Causin, Gerbeau and Nobile 2005). Aitken relaxation (Küttler and Wall 2008) converges in three sweeps where the plain split diverges.

```bash
python .sciml-ecc/skills/audit-multiphysics-coupling/scripts/selftest.py
python .sciml-ecc/skills/run-moose-solver/scripts/check_moose.py --require
```

`run-moose-solver` writes MOOSE inputs from the specs (heat_transfer, solid_mechanics, porous_flow, fsi and phase_field modules), parses the CSV output into the spec's coordinates, and plugs MOOSE into `generate-solver-data` (`--backend moose-bilayer`, `moose-consolidation`, `moose-acoustic`, `moose-phase-field`) and into `run_audit.py` through four adapters. MOOSE comes from INL's conda channel; without it every MOOSE test is skipped. Against the MOOSE 2026.12.14 package the bilayer temperatures match the exact solution to roundoff, displacement and stress to 0.1 percent with 50 cells, the column's pressure to 1.5 percent and its settlement to 0.8 percent. The acoustic-elastic bar is within 0.43 percent of the exact waves and within `1.2e-4` of the pure-Python solver on the same grid; the phase-field bar matches the exact damage and stress to `1e-12` through unloading and reloading. Every deciding contract of the four specs passes; the full check takes about twelve minutes. Declarative packs carry no scripts, so the MOOSE support ships as a built-in skill rather than a pack.

Two findings from the MOOSE runs are written into the skill. MOOSE's phase-field Jacobian leaves out the history field, so Newton converges only linearly; Jacobian-free Newton with it as the preconditioner takes three iterations. And with large load steps the monolithic solve jumped from the homogeneous bar to a cracked one well below the bar's strength, so the input writer cuts every load step to the size of the default path's.

## Uncertainty and Solver Data

`quantify-uncertainty` gives intervals with a coverage guarantee from a calibration set the model never saw, checks the coverage per regime and gives no interval for inputs outside the training data. `generate-solver-data` runs sampling designs through a solver backend and writes each case with its solver settings and a provenance file with SHA-256 hashes; `verify-solver-data` checks the observed order of convergence and the grid convergence index, and rejects split leakage, near-duplicates, mixed solver settings and edits after the sweep. The FEniCSx backend needs `dolfinx` from conda-forge; the bar backend runs anywhere.

## Explainer Structure

Every explainer follows the same eight parts: strong form with units and validity limits, derivation, symbolic check, algorithm, assumptions and limits, worked reference case, map to the person's code, and common mistakes linked to the check that catches each one. Each part can be given at three depths: intuition, engineer and researcher.

```bash
python .sciml-ecc/skills/explain-fem/scripts/check_derivation.py
python .sciml-ecc/skills/explain-fem/scripts/reference_case.py --spec spec.json
```

The symbolic checks need SymPy; the spec validator needs `jsonschema`; the reference cases use the Python standard library only. Each script prints a JSON report and exits non-zero when a check fails or a seeded mistake goes undetected. `examples/physics-ai-explainers`, `examples/physics-audit`, `examples/multiphysics-coupling`, `examples/claim-audits` and `examples/verification-scripts` run them in CI.

See the [roadmap](roadmap.md) for what comes next.
