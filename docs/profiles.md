# Profiles

Profiles are validated, composable selections of agents, canonical skills, rules, command shims, and disabled hooks. `core` is always included.

| Profile                    | Primary concern                                                                                |
| -------------------------- | ---------------------------------------------------------------------------------------------- |
| `core`                     | Architecture, verification, review, reproducibility                                            |
| `pinn`                     | Strong residuals, conditions, losses, training                                                 |
| `vpinn`                    | Weak forms, quadrature, test spaces, boundary terms                                            |
| `neural-operators`         | Function-space contracts and generalization                                                    |
| `fem-ml`                   | Host-solver interfaces, state, tangents, deployment                                            |
| `inverse-problems`         | Identifiability, recovery, uncertainty                                                         |
| `computational-mechanics`  | Mechanics references and numerical verification                                                |
| `constitutive-modeling`    | History, thermodynamics, tensors, load paths                                                   |
| `multiphysics-fracture`    | Coupling, energy, irreversibility, mesh sensitivity                                            |
| `hpc`                      | Runtime, memory, scaling, numerical regression                                                 |
| `paper-reproduction`       | Equation traceability, controlled reproduction, and refactoring of notebooks and research code |
| `atomistic-multiscale`     | Sampling, timescales, cross-scale evidence                                                     |
| `molecular-graph-modeling` | Symmetry, leakage, forces, rollout stability                                                   |
| `physics-ai-core`          | Skill routing, problem specs, method choice, physics audit, uncertainty                        |
| `claim-audit`              | Speedup, residual, rollout, scheme and fine-tuning claims tested, numbers traced to runs       |
| `solver-data`              | Solver sweeps with provenance, convergence and dataset checks                                  |
| `math-tutor`               | Checked explainers for FEM, PINN and VPINN, time integration, coupling                         |
| `thermo-mechanics`         | Coupled heat and deformation: contracts, schemes, surrogates, MOOSE                            |
| `poro-mechanics`           | Biot consolidation: contracts, split stability, surrogates, MOOSE data                         |
| `fluid-structure`          | Interface traction and kinematics, the added-mass effect, MOOSE waves                          |

```bash
sciml-ecc init --profile constitutive-modeling
sciml-ecc install-profile vpinn
sciml-ecc install-profile math-tutor
sciml-ecc list profiles
```

Inherited profiles are resolved parent-first and their assets are de-duplicated.
