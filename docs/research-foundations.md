# Research Foundations

This library converts recurring scientific-software lessons into neutral, reusable agent workflows. It does not copy solver code, datasets, paper text, or project-specific implementations.

## Evidence Policy

Every research-derived profile references records in `assets/provenance/source-index.json`. Each record distinguishes:

- public source metadata;
- general engineering evidence extracted from that source;
- license or reuse boundary;
- domains where the evidence applies.

An evidence statement is a maintainers' generalized interpretation, not a claim that the source authors prescribed a particular coding-agent workflow.

## Provenance Matrix

| Evidence area                      | Generalized workflow                                                                                          | First-party assets                                                                                                                      |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| Weak-form elasticity               | Audit test spaces, quadrature, mappings, and boundary terms                                                   | `vpinn`, `implement-vpinn-weak-form`                                                                                                    |
| Learned constitutive response      | Check state, history, thermodynamics, tensor conventions, and trajectories                                    | `constitutive-modeling`, `verify-thermodynamic-consistency`                                                                             |
| FEM deployment                     | Verify material-point behavior, state transitions, tangents, structural response, and runtime                 | `fem-ml`, `verify-fem-ml-deployment`                                                                                                    |
| Coupled fracture                   | Test uncoupled limits, field scales, energy, irreversibility, mesh, and time sensitivity                      | `multiphysics-fracture`, `diagnose-coupled-loss-scaling`                                                                                |
| Atomistic diffusion                | State timescale and sampling assumptions and compare with independent evidence                                | `atomistic-multiscale`                                                                                                                  |
| Molecular graph models             | Check symmetry, leakage, force consistency, and rollout stability                                             | `molecular-graph-modeling`                                                                                                              |
| Operator learning                  | Define function-space contracts and test resolution and parameter generalization                              | `neural-operators`, `implement-neural-operator`                                                                                         |
| Claims about learned solvers       | Test speedup, residual, rollout, scheme and fine-tuning claims against strong baselines and independent error | `claim-audit`, `audit-speedup-claim`, `audit-residual-claim`, `audit-rollout-stability`, `audit-scheme-dependence`, `audit-fine-tuning` |
| Failed training                    | Measure gradients, times, frequencies and fresh points, and tell the causes apart before changing anything    | `pinn`, `diagnose-training-collapse`                                                                                                    |
| Split leakage                      | Test groups, windows, gaps, copies and scalers separately before a score is reported                          | `design-path-dependent-splits`, `constitutive-modeling`, `neural-operators`, `molecular-graph-modeling`                                 |
| Finished runs and reported numbers | Separate a completed run from a result, and recompute printed numbers from run records                        | `verify-solver-run`, `keep-claim-ledger`                                                                                                |
| Tests of scientific code           | Put one mistake at a time into a copy of the code, and see which ones change the results while all tests pass | `core`, `audit-test-suite`                                                                                                              |

## Product Boundary

Profile, agent, skill, command, rule, and pack names remain domain-based. Bibliographic attribution appears only in provenance records and documentation. No personal portfolio, specimen, or one-off research implementation defines the generic core.
