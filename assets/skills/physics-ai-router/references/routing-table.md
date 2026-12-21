# Routing Table

Signals in a task, the skills that usually answer yes, and the profile that ships them. Use it to suggest a profile when a needed skill is not installed.

| Task signal                                                                      | Skills                                                                       | Profile                 |
| -------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- | ----------------------- |
| A new physics problem, unclear units, boundary conditions or coupling            | `formulate-physics-problem`                                                  | `physics-ai-core`       |
| "Explain", "derive", "why does", "teach me", a weak form or element matrix       | `explain-fem`                                                                | `math-tutor`            |
| PINN loss, collocation, hard or soft boundary conditions, VPINN test functions   | `explain-pinn-and-vpinn`, `implement-pinn-loss`, `implement-vpinn-weak-form` | `math-tutor`, `pinn`    |
| Time stepping, stability limit, Newmark, causality in transient training         | `explain-time-integration`                                                   | `math-tutor`            |
| A residual, source term or boundary implementation to verify                     | `add-manufactured-solution-test`, `implement-pde-residual`                   | `core`, `pinn`          |
| Learned material laws, dissipation, objectivity                                  | `verify-thermodynamic-consistency`                                           | `constitutive-modeling` |
| Coupled fields, staggered schemes, loss scaling between fields                   | `diagnose-coupled-loss-scaling`                                              | `multiphysics-fracture` |
| Operator learning, resolution generalization                                     | `implement-neural-operator`                                                  | `neural-operators`      |
| A model inside a finite element solver                                           | `verify-fem-ml-deployment`, `verify-consistent-tangent`                      | `fem-ml`                |
| "Which method", PINN or neural operator or graph network, "do we need ML at all" | `choose-physics-ai-method`                                                   | `physics-ai-core`       |
| Which library or version, install problems, PhysicsNeMo, DeepXDE, FEniCSx        | `map-to-framework`                                                           | `physics-ai-core`       |
| "Does the model respect" conservation, symmetry, causality, bounds or units      | `write-physics-contracts`, `run-physics-audit`                               | `physics-ai-core`       |
| Error bars, confidence, coverage, inputs outside the training data               | `quantify-uncertainty`                                                       | `physics-ai-core`       |
| Training data from a solver, parameter sweeps, mesh convergence, split leakage   | `generate-solver-data`, `verify-solver-data`                                 | `solver-data`           |
| Translating a paper into code                                                    | `paper-to-implementation`                                                    | `core`                  |

When two rows match, route the formulation or explanation row first: a wrong problem statement makes every later step wrong.
