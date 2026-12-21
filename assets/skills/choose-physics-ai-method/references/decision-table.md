# Decision Table

The rules in `scripts/choose_method.py`, written out so they can be argued with. Each row adds or removes points; the method with the most points is the first candidate, not the answer. Change a rule here and in the script together, and run `scripts/reference_case.py` afterwards.

## Task Fields

| Field                | Values                                                 | Ask                                                                     |
| -------------------- | ------------------------------------------------------ | ----------------------------------------------------------------------- |
| `physics_known`      | true, false                                            | Are the governing equations known and trusted?                          |
| `constitutive_known` | true, false                                            | Is the material law known?                                              |
| `queries`            | number                                                 | How many model evaluations are needed after training?                   |
| `parameters`         | number                                                 | How many scalar inputs vary between queries?                            |
| `input_fields`       | true, false                                            | Do inputs include whole fields, such as coefficients or initial states? |
| `outputs`            | `scalars`, `fields`                                    | Are quantities of interest enough, or are whole fields needed?          |
| `geometry`           | `fixed`, `parametric`, `varying-mesh`                  | Does the domain change between queries, and does its mesh?              |
| `grid`               | `structured`, `unstructured`                           | What does the discretisation look like?                                 |
| `data`               | `none`, `sparse-measurements`, `solver`, `experiments` | What data exists or can be generated?                                   |
| `inverse`            | true, false                                            | Are unknown parameters or fields to be inferred?                        |
| `transient`          | true, false                                            | Is the response time dependent?                                         |
| `accuracy`           | number                                                 | Relative error target.                                                  |
| `regularity`         | `smooth`, `low`                                        | Are there corners, cracks, point loads or rough coefficients?           |

## Rules

| Condition                                               | Raises                                          | Lowers                                           | Why                                                                                                  |
| ------------------------------------------------------- | ----------------------------------------------- | ------------------------------------------------ | ---------------------------------------------------------------------------------------------------- |
| Fewer than 100 queries                                  | solve directly (+4)                             |                                                  | Training data alone would cost more solves than the task.                                            |
| 10,000 or more queries                                  | every surrogate (+2)                            | solve directly (−2)                              | A surrogate pays for its training data.                                                              |
| Accuracy tighter than 0.1%                              | solve directly, ROM (+3)                        | PINN, VPINN, neural operator, graph network (−2) | Learned surrogates rarely reach it; ROM error is controlled by the retained modes.                   |
| Equations unknown                                       | regression, neural operator, graph network (+1) | PINN, VPINN, solve directly, ROM (−4)            | Physics losses and projection need the equations.                                                    |
| Balance laws known, material law unknown                | FEM-ML hybrid (+5)                              |                                                  | Learn only what is missing and keep the verified solver.                                             |
| Material law known                                      |                                                 | FEM-ML hybrid (−2)                               | Nothing is missing that a learned component would fill.                                              |
| No data                                                 | PINN, VPINN (+2) if equations are known         | data-driven methods (−3)                         | Residual-based training needs no labels.                                                             |
| Sparse measurements only                                |                                                 | data-driven methods (−2)                         | Too few labels for a data-driven surrogate; they fit a physics loss as a data term instead.          |
| Inverse problem                                         | PINN, VPINN (+3), solve directly (+2)           | neural operator, graph network (−1)              | Unknowns enter the residual loss directly; adjoint optimisation with the solver is the reference.    |
| Smooth solution, known equations                        | PINN (+0.5)                                     |                                                  | The strong residual by automatic differentiation is the simplest physics loss.                       |
| Low regularity                                          | VPINN, solve directly (+2)                      | PINN (−2)                                        | Weak forms need fewer derivatives than strong residuals.                                             |
| Scalar outputs, at most 10 scalar inputs                | regression (+3)                                 | neural operator, graph network (−1)              | A field-to-field model is more than the task needs.                                                  |
| Field outputs, at most 10 scalar inputs, fixed geometry | ROM (+3)                                        |                                                  | Snapshots of one mesh compress well.                                                                 |
| Inputs are whole fields                                 | neural operator (+3)                            | regression, ROM (−2)                             | Operator learning maps function to function.                                                         |
| Mesh changes between queries                            | graph network (+4)                              | neural operator (−1), ROM (−2)                   | Graph networks take the mesh as input; grid operators need resampling; a POD basis assumes one mesh. |
| Structured grid, mesh does not change                   | neural operator (+1)                            |                                                  | Spectral operators work on regular grids.                                                            |
| Transient                                               | neural operator, graph network (+0.5)           | PINN (−0.5)                                      | Autoregressive rollouts are common; long windows strain PINN training.                               |

## Methods

| Method               | Use when                                                      | Main risk                                         | Verify with                                                                                 |
| -------------------- | ------------------------------------------------------------- | ------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| Solve directly       | Few queries, tight accuracy, inverse problems with an adjoint | Cost                                              | `generate-solver-data`, `verify-solver-data`, `add-manufactured-solution-test`              |
| Reduced-order model  | Fixed mesh, few parameters, many queries                      | Parameters outside the snapshot range             | `verify-solver-data`, `quantify-uncertainty`, `run-physics-audit`                           |
| Regression surrogate | Few scalar inputs to few scalar outputs                       | Extrapolation without warning                     | `quantify-uncertainty`, `run-physics-audit`                                                 |
| PINN                 | Known smooth physics, little data, inverse problems           | Loss balance, spectral bias, slow convergence     | `implement-pinn-loss`, `add-manufactured-solution-test`, `run-physics-audit`                |
| VPINN                | Known physics with low regularity                             | Quadrature and test-function choice               | `implement-vpinn-weak-form`, `run-physics-audit`                                            |
| Neural operator      | Field inputs, structured grids, many queries                  | Resolution leakage, aliasing, out-of-range inputs | `implement-neural-operator`, `run-physics-audit`, `quantify-uncertainty`                    |
| Graph network        | Meshes that change between queries                            | Long rollouts drift; message passing range        | `verify-solver-data`, `run-physics-audit`, `quantify-uncertainty`                           |
| FEM-ML hybrid        | Known balance laws, unknown material law                      | Thermodynamic admissibility, tangent consistency  | `verify-thermodynamic-consistency`, `verify-consistent-tangent`, `verify-fem-ml-deployment` |

## Limits

The rules encode common practice, not a benchmark. Two methods within one point of each other are both worth a pilot. The table does not know about compute budget, team experience or existing code, which can outweigh every row.
