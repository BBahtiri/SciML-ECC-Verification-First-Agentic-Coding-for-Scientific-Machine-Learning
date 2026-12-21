# Routing Table

Signals in a task, the skills that usually answer yes, and the profile that ships them. Use it to suggest a profile when a needed skill is not installed.

| Task signal                                                                    | Skills                                                                       | Profile                 |
| ------------------------------------------------------------------------------ | ---------------------------------------------------------------------------- | ----------------------- |
| A new physics problem, unclear units, boundary conditions or coupling          | `formulate-physics-problem`                                                  | `physics-ai-core`       |
| "Explain", "derive", "why does", "teach me", a weak form or element matrix     | `explain-fem`                                                                | `math-tutor`            |
| PINN loss, collocation, hard or soft boundary conditions, VPINN test functions | `explain-pinn-and-vpinn`, `implement-pinn-loss`, `implement-vpinn-weak-form` | `math-tutor`, `pinn`    |
| Time stepping, stability limit, Newmark, causality in transient training       | `explain-time-integration`                                                   | `math-tutor`            |
| A residual, source term or boundary implementation to verify                   | `add-manufactured-solution-test`, `implement-pde-residual`                   | `core`, `pinn`          |
| Learned material laws, dissipation, objectivity                                | `verify-thermodynamic-consistency`                                           | `constitutive-modeling` |
| Coupled fields, staggered schemes, loss scaling between fields                 | `diagnose-coupled-loss-scaling`                                              | `multiphysics-fracture` |
| Operator learning, resolution generalization                                   | `implement-neural-operator`                                                  | `neural-operators`      |
| A model inside a finite element solver                                         | `verify-fem-ml-deployment`, `verify-consistent-tangent`                      | `fem-ml`                |
| Translating a paper into code                                                  | `paper-to-implementation`                                                    | `core`                  |

When two rows match, route the formulation or explanation row first: a wrong problem statement makes every later step wrong.
