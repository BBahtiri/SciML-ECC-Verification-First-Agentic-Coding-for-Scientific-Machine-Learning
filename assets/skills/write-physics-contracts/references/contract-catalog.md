# Contract Catalog

Contracts to start from for each physics family, with the check that executes each one. Pick the ones whose statement is true for the person's problem; a contract that does not hold for the physics is worse than none.

## Every Family

| Contract                   | Kind               | Check                            | Holds when                                        |
| -------------------------- | ------------------ | -------------------------------- | ------------------------------------------------- |
| Prescribed values hold     | boundary-condition | `boundary-value`                 | Dirichlet data are known                          |
| Prescribed fluxes hold     | boundary-condition | `boundary-value` with `quantity` | Neumann or traction data are known                |
| No input, no response      | zero-input         | `zero-input`                     | Homogeneous problem with zero loads and zero data |
| Units convert consistently | unit-consistency   | `unit-scaling`                   | Always; list the dimension of every parameter     |

## Linear Problems

Linear elasticity, linear heat conduction, Darcy flow, Stokes flow, linear viscoelasticity.

| Contract                  | Kind               | Check                                                | Holds when                                                 |
| ------------------------- | ------------------ | ---------------------------------------------------- | ---------------------------------------------------------- |
| Loads superpose           | superposition      | `superposition`                                      | Prescribed values are zero; otherwise use homogeneity only |
| Response scales with load | superposition      | `superposition` with `additivity: false`             | Same as above                                              |
| Equilibrium or balance    | governing-equation | `residual-1d`, `flux-balance-1d`, `adapter-residual` | The operator is known                                      |
| Mirror or uniformity      | symmetry           | `mirror-symmetry`                                    | Geometry, loads and material share the symmetry            |

## Material Laws

Elastic, viscoelastic, plastic and damage models, learned or hand-written.

| Contract                        | Kind                        | Check                                   | Holds when                                                                       |
| ------------------------------- | --------------------------- | --------------------------------------- | -------------------------------------------------------------------------------- |
| Objectivity                     | frame-invariance            | `frame-invariance`                      | Isotropic laws; for anisotropy rotate the structure tensors too, with an adapter |
| No energy from cycles           | thermodynamic-admissibility | `cyclic-dissipation`                    | Always for isothermal closed cycles                                              |
| Stress uses only the past       | causality                   | `causality` with `model: material`      | Always                                                                           |
| Damage in [0, 1], never heals   | physical-bound              | `bounds` with `monotone: nondecreasing` | Damage and other irreversible variables                                          |
| Stress inside the yield surface | physical-bound              | `bounds` with `output: von_mises`       | Perfect plasticity, or a hardening bound                                         |

## Transient Problems

| Contract                    | Kind       | Check                                     | Holds when              |
| --------------------------- | ---------- | ----------------------------------------- | ----------------------- |
| Response uses only the past | causality  | `causality`                               | Always                  |
| At rest without load        | zero-input | `zero-input` with `times` and `histories` | Zero initial conditions |

## Coupled Problems

| Contract                                | Kind                 | Check                                        | Holds when                                                     |
| --------------------------------------- | -------------------- | -------------------------------------------- | -------------------------------------------------------------- |
| Uncoupled limit                         | coupling-consistency | `uncoupled-limit`                            | A coupling coefficient can be set to zero                      |
| Each single physics holds               | governing-equation   | per field                                    | Write the single-field contracts for each field                |
| Field continuous across an interface    | coupling-consistency | `interface-continuity`                       | Perfect bonding or contact: temperature, displacement          |
| Flux continuous across an interface     | coupling-consistency | `interface-continuity` with `left`, `right`  | Heat flux or traction, with each side's material               |
| Coupled balance in mixed fields         | governing-equation   | `residual-1d` with `fields`                  | The coupled operator is known (total stress, fluid mass)       |
| Energy in equals stored plus dissipated | conservation         | `energy-balance`                             | A free energy and a dissipation rate are known                 |
| Short-time and long-time limits         | coupling-consistency | `limit-value` with `fix`                     | Undrained or drained, adiabatic or isothermal limits are known |
| One field ignores another               | coupling-consistency | `uncoupled-limit` with `driver`              | One-way coupling: temperature ignores stiffness                |
| No coupling, no coupled response        | coupling-consistency | `uncoupled-limit` with `set` and `expect: 0` | Setting the coupling coefficient to zero removes the response  |

`audit-multiphysics-coupling` carries four worked specs (thermo-mechanics, poro-mechanics, phase-field fracture, fluid-structure interaction) with every contract above.

## Operators and Mesh Surrogates

| Contract                   | Kind                   | Check                    | Holds when                                  |
| -------------------------- | ---------------------- | ------------------------ | ------------------------------------------- |
| Converges under refinement | resolution-convergence | `resolution-convergence` | The model accepts a resolution or mesh size |

## Tolerances

Set each tolerance from the physics and the number format before any training, never from the first results. In float64 a contract that holds exactly, such as zero input, can use `1e-12`; checks with finite differences need room for the truncation error of the chosen `step`. In float32 start near `1e-5`. Write the reason next to every tolerance.
