# Changelog

## 0.4.0

The first release under the name Physics AI Skills and the first version on npm: `npm install --global physics-ai-skills`. It has 46 skills in 20 profiles.

- Make the coding agents load what is installed. Until now Claude Code loaded none of the skills and roles, and its commands had other names than the documentation. Every `--harness` now adds skill entries where that agent looks for them, Claude Code gets its roles and the `/sciml:<name>` commands, and Cursor gets its rules as `.mdc` files.
- List the installed skills in `AGENTS.md`, give commands and roles their real names there, and refresh it with `sciml-ecc update`.
- Install `refactor-research-code`, `package-notebook-as-library` and their commands with `paper-reproduction`. No profile shipped them before.
- Offer all eight harnesses when `sciml-ecc init` asks. If you set up a repository with 0.3.0, `update` reports the old `.claude/commands/sciml-*.md` and `.cursor/rules/*.md` files as orphaned, and you can delete them.
- Fix the globally installed `sciml-ecc` command on Linux and macOS, where it printed nothing and did nothing.
- Rename the project to Physics AI Skills, and the repository and the npm package to `physics-ai-skills`. The `sciml-ecc` command and the `.sciml-ecc/` folder keep their names. If you installed 0.3.0 from source, run `npm uninstall --global sciml-ecc` before you install the new package.
- Rewrite the README and list every skill in `docs/skills.md`.
- Remove the copy of the toolkit that was installed into this repository, and the finished v0.2-v0.3 plan. `AGENTS.md` now describes how to work on this repository.
- Remove the agent benchmark: the `benchmark` command, the comparison pilot, the paper-model comparison and their docs. The mutation cases, and the skill, agent and command for benchmarking your own models, stay.
- Add the `physics-ai-core` profile with the `physics-ai-router` and `formulate-physics-problem` skills.
- Add a physics problem spec schema with thirteen kinds of physics contracts, two example specs and a validator.
- Add the `math-tutor` profile with `explain-fem`, `explain-pinn-and-vpinn` and `explain-time-integration`, each with a SymPy derivation check, a pure-Python reference case and seeded mistakes that must be detected.
- Install the `scripts/` and `references/` files a skill ships, and fail the catalog check when a skill cites a file it does not ship.
- Add the `physics-ai-explainers` example, run in CI with SymPy and jsonschema.
- Make physics contracts executable: a contract may carry a `probe`, one of 14 checks with its arguments, and the validator checks that the probe tests the contract's kind.
- Add `write-physics-contracts` and `run-physics-audit`, which runs every contract against a model through a three-function adapter and searches the parameter ranges for violations. Its self-test seeds 15 defects whose validation error stays below 1% and shows the contracts catch every one.
- Add `quantify-uncertainty` with split and normalised conformal intervals, per-regime coverage and out-of-range flags.
- Add `generate-solver-data` with Latin hypercube, Halton and grid designs, a pure-Python bar backend and a FEniCSx heat backend, and `verify-solver-data` with observed order, GCI, split leakage and provenance checks.
- Add `choose-physics-ai-method` with a transparent decision table and `map-to-framework` with checked versions and entry points for FEniCSx, PhysicsNeMo, neuraloperator, DeepXDE, PyTorch, JAX and scikit-learn, handing over to NVIDIA's PhysicsNeMo skills.
- Add the `solver-data` profile; give `constitutive-modeling` and `multiphysics-fracture` the audit skills.
- Grow the mutation cases from 9 to 23 and let a case name the runnable defect that reproduces it.
- Add an optional `method` block to the problem spec and the `physics-audit` example.
- Add coupled probes: several fields in one expression, time derivatives in `t`, fixed parameters for limits, geometric point sets, and the checks `interface-continuity`, `energy-balance` and `limit-value`. Non-finite model outputs now fail a contract.
- Add `audit-multiphysics-coupling` with three coupled reference problems (thermo-elastic bilayer, Terzaghi consolidation, phase-field bar), their specs with 40 contracts, coupled solvers and a self-test with ten coupling defects.
- Add `explain-multiphysics-coupling` with SymPy checks of the coupled derivation and split stability, and a consolidation reference case.
- Add `implement-coupled-surrogate` and `implement-mesh-graph-surrogate`, each with a reference case and planted mistakes.
- Add `run-moose-solver`: MOOSE inputs, runs and parsed output for the bilayer and consolidation, data backends for `generate-solver-data` and audit adapters, checked end to end against the MOOSE 2026.12.14 conda package; its tests skip without MOOSE.
- Add the `thermo-mechanics` and `poro-mechanics` profiles; extend `multiphysics-fracture`, `constitutive-modeling`, `math-tutor`, `neural-operators` and `solver-data`; add seven verified sources.
- Grow the mutation cases from 23 to 33 and add the `multiphysics-coupling` example.
- Add fluid-structure coupling to `audit-multiphysics-coupling`: a pressure pulse that crosses from an acoustic fluid into an elastic bar, exact by wave tracing, with a 12-contract spec, a monolithic finite element solver and five planted defects (52 contracts and 15 defects in all).
- Add the added-mass effect to `explain-multiphysics-coupling`: SymPy checks of the Dirichlet-Neumann sweep factor, the relaxation bound and Aitken's exactness, and a piston reference case where the plain split diverges and Aitken converges in three sweeps.
- Extend `run-moose-solver` to the acoustic-elastic bar (fsi module) and the phase-field bar (phase_field module), with adapters, data backends and checks against the exact solutions; history load steps are sub-stepped so the monolithic solve stays on the homogeneous solution.
- Make the phase-field bar's causality contract lower the path after the split, so every history stays below the bar's strength.
- Add the `fluid-structure` profile and two verified sources; give `multiphysics-fracture` the MOOSE skill; grow the mutation cases from 33 to 38.
- Add the `claim-audit` profile with three skills that test a claim before it is published, each with a checker, a documented file format and a reference case: `audit-speedup-claim` (matched accuracy, strong baseline, break-even, runtime share), `audit-residual-claim` (conditions checked separately, ranking by error instead of residual, checked error bounds) and `audit-rollout-stability` (error growth, invariants, spectrum, persistence).
- Give `neural-operators`, `pinn`, `hpc` and `molecular-graph-modeling` the claim audits that apply to them, and add four verified sources.
- Add a `reporting` category for mutation cases, grow the cases from 38 to 53, and add the `claim-audits` example.
- Give `add-manufactured-solution-test` scripts that derive the source term and boundary data of a chosen solution, reject solutions that would hide a bug, and measure the observed order, with a transport solver and six planted bugs as the reference case.
- Give `design-path-dependent-splits` a checker for groups that cross splits, windows labelled as their own groups, copied trajectories, forecast splits without a gap and scalers fitted on test data, with a reference case of five planted mistakes and measured error rates.
- Give `neural-operators` and `molecular-graph-modeling` the split checks, add one verified source, grow the mutation cases from 53 to 62 with a runnable defect for two older ones, and add the `verification-scripts` example.
- Add `verify-solver-run`, eight gates between a finished solver run and a result: completion, inputs used, solver convergence, steady state, balances, mesh and time step error, bounds and an outside reference. Its reference case is a two-layer wall with seven planted mistakes that all end with exit code 0.
- Add `keep-claim-ledger`, which recomputes every number printed in a Markdown or LaTeX report from run records and finds left-out seeds, failed or edited runs, uncommitted code and sweeps that never reached the code, with eight planted mistakes.
- Ship them with `solver-data`, the multiphysics profiles, `claim-audit` and `paper-reproduction`, add two verified sources, and grow the mutation cases from 62 to 77.
- Give `diagnose-training-collapse` a triage script that names the cause of a failed PINN training from measurements, a documented measurement format with logging code for PyTorch and JAX, and a reference case of seven small networks that fail for known reasons. Add four verified sources and grow the mutation cases from 77 to 84.
- Add `audit-scheme-dependence`, which finds out whether a model learned the equation or the numerical error of its training solver. It projects the model's error on the solver's error, checks the reference and a second scheme, and repeats the run with a finer time step and grid. Ship it with `claim-audit`, `neural-operators` and `solver-data`, add three verified sources, and grow the mutation cases from 84 to 89.
- Add `audit-fine-tuning`, which decides whether fine-tuning a foundation model is worth it. It compares what the pretraining data cover with what the problem needs, and tests the fine-tuned model against persistence, a small model and the same network trained from scratch with the same budget, also on the part that pretraining does not cover. Ship it with `claim-audit` and `neural-operators`, add three verified sources, and grow the mutation cases from 89 to 96.
- Add `audit-test-suite`, which finds out which mistakes in the physics a test suite would notice. It puts one mistake at a time into a copy of the code, such as a wrong sign, a missing source, a swapped boundary type or the state of the wrong time level, and lists the ones that change the results while all tests pass. Python code is changed automatically, other languages through changes in the plan. Ship it with `core`, add five verified sources, and grow the mutation cases from 96 to 103.
- Add tests to five of our own examples, where the new skill found mistakes that nobody would have noticed.

## 0.3.0

- Add manifest schema migration and profile composition.
- Add safe update planning, conflict classification, backups, and strict doctor checks.
- Add VPINN, FEM-ML, inverse-problem, computational-mechanics, HPC, paper-reproduction, constitutive, multiphysics, atomistic, molecular-graph, and expanded neural-operator profiles.
- Add neutral research provenance and mutation-based evaluation cases.
- Add declarative content packs and contributed custom profiles.
- Add disabled-by-default instruction hooks.
- Add Continue, OpenCode, Windsurf, and Gemini harness adapters.
- Add four lightweight scientific verification examples.

## 0.1.0

- Initial TypeScript CLI, core/PINN/operator profiles, safe installation, doctor, and generic/Claude/Cursor/Codex exports.
