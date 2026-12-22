# MOOSE Inputs

How `scripts/moose_problems.py` turns each spec into a MOOSE input, and what to keep when writing a new one. Object names are those of MOOSE's framework and its heat_transfer, solid_mechanics, porous_flow, fsi and phase_field modules.

## Thermo-Elastic Bilayer

| Spec                                     | MOOSE                                                                                                              |
| ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| Bar `[0, L]`, interface at `x = a`       | `GeneratedMeshGenerator` (`dim = 1`) and `SubdomainBoundingBoxGenerator` for block 1                               |
| `-(k T')' = s`                           | `HeatConduction` and `HeatSource` kernels with `use_displaced_mesh = false`, `HeatConductionMaterial` per block    |
| `sigma = E (u' - alpha T)`, `sigma' = 0` | `Physics/SolidMechanics/QuasiStatic` with `strain = SMALL`, the eigenstrain `thermal_strain` and `temperature = T` |
| Thermal strain                           | `ComputeThermalExpansionEigenstrain` per block, `stress_free_temperature = 0`                                      |
| Uniaxial stress                          | `ComputeIsotropicElasticityTensor` with `poissons_ratio = 0`, `ComputeLinearElasticStress`                         |
| `T = 0`, `u = 0` at both ends            | `DirichletBC` on `left` and `right`                                                                                |

The number of cells must put `x = a` on a node, so each element lies in one material. Linear elements give nodal temperatures that are exact in one dimension; displacement and stress converge at second order.

`HeatConduction` runs on the displaced mesh by default, which makes the heat equation feel the thermal expansion: at the spec's values that moved every temperature by half a percent. The small-strain spec conducts on the reference mesh. `temperature = T` puts the thermal strain's dependence on `T` into the Jacobian; without it Newton stalls.

## Terzaghi Consolidation

Follows MOOSE's own Terzaghi test (`modules/porous_flow/test/tests/poro_elasticity/terzaghi_basicthm.i`).

| Spec                        | MOOSE                                                                                                       |
| --------------------------- | ----------------------------------------------------------------------------------------------------------- |
| Confined column, depth `H`  | `GeneratedMeshGenerator` (`dim = 3`, one element across, `nz` along); sides fixed normally                  |
| Biot coupling, constant `M` | `PorousFlowBasicTHM` with `coupling_type = HydroMechanical`, `multiply_by_density = false`                  |
| Constrained modulus `Kv`    | `ComputeElasticityTensor`, `C_ijkl = 'lambda mu'` with `lambda = Kv / 2`, `mu = Kv / 4`                     |
| Biot modulus `M`            | `PorousFlowConstantBiotModulus`; the fluid bulk modulus is chosen so it returns `M`                         |
| Mobility `kappa`            | `PorousFlowPermeabilityConst` with `kappa * viscosity`, `SimpleFluidProperties` viscosity                   |
| Drained top, load `q`       | `DirichletBC` on porepressure and `NeumannBC` (`-q`) on `disp_z` at `front`                                 |
| Load history                | `PiecewiseConstant` (`LEFT_INCLUSIVE`) of `-q` and `FunctionNeumannBC`; a step of `1e-6 t` before each jump |
| Time steps                  | `TimeSequenceStepper`, geometric from `1e-4` of the consolidation time                                      |

MOOSE's column runs from the base (`z = 0`) to the top (`z = H`); the parser turns it into the spec's depth `x = H - z` and downward displacement `u = -disp_z`. With `alpha = 1` the Biot modulus is `phi / Kf`; for `alpha < 1` the skeleton compliance enters too, and the writer refuses values that no positive fluid modulus can give.

## Acoustic-Elastic Bar

Follows MOOSE's own structure-acoustic test (`modules/fsi/test/tests/fsi_acoustics/1D_struc_acoustic/1D_struc_acoustic.i`), in SI units and with small strain.

| Spec                                                     | MOOSE                                                                                                                       |
| -------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| Bar `[0, a]` (block 0), fluid `[a, L]` (1)               | `CartesianMeshGenerator` (`dim = 1`, `dx = 'a L-a'`, `ix` per block) and `SideSetsBetweenSubdomainsGenerator` (primary 1)   |
| Fluid `p_tt / c_f^2 - p_xx = 0`                          | `Diffusion` and `AcousticInertia` on `p` in block 1, `inv_co_sq = 1 / c_f^2` from a `GenericConstantMaterial`               |
| Bar `rho_s u_tt = (M u_x)_x`                             | `StressDivergenceTensors` and `InertialForce` on `disp_x` in block 0, `density` material, `ComputeSmallStrain`              |
| Confined modulus `M = E (1 - nu) / ((1 + nu)(1 - 2 nu))` | `ComputeIsotropicElasticityTensor` with `youngs_modulus` and `poissons_ratio`: a one-dimensional mesh is laterally confined |
| `sigma = -p` and `p_x = -rho_f u_tt` at `x = a`          | `StructureAcousticInterface` with `variable = p`, `neighbor_var = disp_x`, `D = rho_f`                                      |
| Free end, pulse `P sin^2(pi t / tp)` at `x = L`          | nothing at `left` (natural); `FunctionDirichletBC` with a `ParsedFunction` on `p` at `right`                                |
| Time integration                                         | `NewmarkBeta` (`beta = 1/4`, `gamma = 1/2`), the velocity from `TestNewmarkTI`                                              |

Each medium gets the same number of elements per pulse length `c tp`, and the step is half the shorter element transit time, as in `AcousticElasticFE` of `audit-multiphysics-coupling`. With the same grid and step, MOOSE and that pure-Python solver agree to `1.2e-4` of `P` in pressure at every step: the two are the same discretisation. At 80 elements per pulse MOOSE is within `0.43%` of the traced waves at five times, and at 40 it passes all twelve contracts of the spec. A run at 40 per pulse (268 elements, 1153 steps) takes about 13 s.

## Phase-Field Bar

Follows MOOSE's phase-field fracture test without a time derivative (`modules/combined/test/tests/phase_field_fracture/crack2d_iso_wo_time.i`).

| Spec                                               | MOOSE                                                                                                                             |
| -------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `sigma = (1 - d)^2 E <eps>+ + E <eps>-`            | `ComputeLinearElasticPFFractureStress`, `decomposition_type = strain_spectral`, Lame pair `(0, E / 2)` so `psi+ = E <eps>+^2 / 2` |
| `(Gc / l + 2 H) d - Gc l d'' = 2 H`                | `AllenCahn` on `F` (sum of the elastic energy and `c^2 Gc / (2 l)`) and `ACInterface` with `kappa = Gc l`, mobility `L = 1`       |
| `H = max(H_old, psi+)` at the current displacement | `use_current_history_variable = true`, the history the staggered solve converges to                                               |
| Degradation `(1 - d)^2`                            | `DerivativeParsedMaterial` named `degradation`                                                                                    |
| Coupling in the mechanics Jacobian                 | `PhaseFieldFractureMechanicsOffDiag`                                                                                              |
| `u(0) = 0`, `u(L) = ubar(t)`                       | `DirichletBC` at `left`; `FunctionDirichletBC` with the spec's load path as a `ParsedFunction` at `right`                         |
| Load histories                                     | `PiecewiseLinear` over the step number, sub-stepped (below)                                                                       |

The history field is left out of MOOSE's Jacobian, so Newton with the assembled Jacobian converges only linearly (by a factor of about 0.47 per iteration); `solve_type = PJFNK` with that Jacobian as the preconditioner converges in three iterations. The run follows the default path in 800 steps of 0.0025 and matches the exact homogeneous answer to `4e-13` in damage and `2e-12` in stress, through the unloading (damage held) and the reloading past the first peak.

A monolithic Newton solve can jump to another solution when the load step is large. With one step per entry of an 81-point history, Newton left the homogeneous bar at 84% of the strain at its strength and converged to a localised one with damage 0.70 at one node, though the homogeneous bar is stable there. The writer therefore cuts every history step into sub-steps that change `ubar` by no more than the default path's largest step; the end displacement is linear in between, so the history field at each entry is the same. Past the bar's strength the homogeneous bar bifurcates and MOOSE stops (the solve fails down to the smallest step), while the staggered pure-Python solver follows the unstable homogeneous branch. The specs keep every history below the strength.

## Solver Settings

All four inputs use Newton (Jacobian-free for the phase-field bar) with a full single-matrix preconditioner and a direct solve (`-pc_type lu`), without a line search, so a reference run differs from the exact solution only by its discretisation.

- Bilayer: `automatic_scaling = true`, `nl_rel_tol = 1e-10`.
- Consolidation: the residuals come in newtons and in cubic metres per second. Each variable's `scaling` divides them by the load on the cross-section, `q A`, and by the drained flux, `kappa q A / H`, so `nl_rel_tol = nl_abs_tol = 1e-10` are dimensionless and lie above roundoff. Unscaled, the displacement residual's roundoff (about `1e-10` N) sat above the absolute tolerance and every step after the first failed.
- Acoustic-elastic bar: the bar's residual (newtons per unit area) is scaled by `1 / P`, the fluid's (`int p_x q_x`, of the size `P / hf`) by `hf / P`.
- Phase-field bar: the mechanics residual is scaled by the strength `1 / (E eps_c)`, the damage residual by `l / (Gc h)`; `nl_rel_tol = nl_abs_tol = 1e-12`.
- PorousFlow's time derivatives are backward Euler, first order in the step. The energy-balance contract closes its budget to 0.5 percent with about 300 geometric steps, so the consolidation adapter uses 400. The time grid depends only on the parameters and the end time, so runs on different meshes share their time error and a grid study sees the spatial error alone.

## Outputs

The bilayer and the column write every nodal value as a `PointValue` postprocessor named `<field>_<index>` in one CSV file, so a run is parsed without a mesh reader. Points use `use_displaced_mesh = false`.

The transient bars write `NodalValueSampler` and `ElementValueSampler` vector postprocessors instead, sorted by `x`, one CSV per step, with `time_data = true` for the times. One `PointValue` per node costs about half a millisecond per step each: the acoustic bar's 539 of them took 5.5 minutes over 1153 steps, the samplers 13 s.

## New Problems

- Take every parameter, unit and range from the problem spec; write no numbers into the input by hand.
- Compare with an exact or manufactured solution before using the solver for data.
- Keep the direct solver (`-pc_type lu`) and tight nonlinear tolerances for small reference problems, so differences come from the discretisation, not the solve.
- Linear time and space interpolation between nodes and outputs is what the adapters return: pointwise derivative contracts then measure the interpolant (see `audit-multiphysics-coupling`). `check_moose.py` lists them per problem: equilibrium in each layer and the interface flux and traction of the bilayer; the sealed base, total-stress equilibrium and fluid mass balance of the column; the free end of the acoustic bar, where the stress is one element's value half an element away.
- Check each object's parameters against the installed MOOSE (`moose-opt --json --search <Object>`) before the first run; parameter names move between releases (for example, the Allen-Cahn mobility is the material property `L`, not a `mobility_name`).
- Raise when a step fails to converge if the comparison depends on the time grid: MOOSE cuts the step and carries on, which moves the outputs.
