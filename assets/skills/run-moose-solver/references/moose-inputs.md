# MOOSE Inputs

How `scripts/moose_problems.py` turns each spec into a MOOSE input, and what to keep when writing a new one. Object names are those of MOOSE's framework and its heat_transfer, solid_mechanics and porous_flow modules.

## Thermo-Elastic Bilayer

| Spec                                     | MOOSE                                                                                           |
| ---------------------------------------- | ----------------------------------------------------------------------------------------------- |
| Bar `[0, L]`, interface at `x = a`       | `GeneratedMeshGenerator` (`dim = 1`) and `SubdomainBoundingBoxGenerator` for block 1            |
| `-(k T')' = s`                           | `HeatConduction` and `HeatSource` kernels, `HeatConductionMaterial` per block                   |
| `sigma = E (u' - alpha T)`, `sigma' = 0` | `Physics/SolidMechanics/QuasiStatic` with `strain = SMALL` and the eigenstrain `thermal_strain` |
| Thermal strain                           | `ComputeThermalExpansionEigenstrain` per block, `stress_free_temperature = 0`                   |
| Uniaxial stress                          | `ComputeIsotropicElasticityTensor` with `poisson_ratio = 0`, `ComputeLinearElasticStress`       |
| `T = 0`, `u = 0` at both ends            | `DirichletBC` on `left` and `right`                                                             |

The number of cells must put `x = a` on a node, so each element lies in one material. Linear elements give nodal temperatures that are exact in one dimension; displacement and stress converge at second order.

## Terzaghi Consolidation

Follows MOOSE's own Terzaghi test (`modules/porous_flow/test/tests/poro_elasticity/terzaghi_basicthm.i`).

| Spec                        | MOOSE                                                                                               |
| --------------------------- | --------------------------------------------------------------------------------------------------- |
| Confined column, depth `H`  | `GeneratedMeshGenerator` (`dim = 3`, one element across, `nz` along); sides fixed normally          |
| Biot coupling, constant `M` | `PorousFlowBasicTHM` with `coupling_type = HydroMechanical`, `multiply_by_density = false`          |
| Constrained modulus `Kv`    | `ComputeElasticityTensor`, `C_ijkl = 'lambda mu'` with `lambda = Kv / 2`, `mu = Kv / 4`             |
| Biot modulus `M`            | `PorousFlowConstantBiotModulus`; the fluid bulk modulus is chosen so it returns `M`                 |
| Mobility `kappa`            | `PorousFlowPermeabilityConst` with `kappa * viscosity`, `SimpleFluidProperties` viscosity           |
| Drained top, load `q`       | `DirichletBC` on porepressure and `NeumannBC` (`-q`) on `disp_z` at `front`                         |
| Load history                | `PiecewiseConstant` (`LEFT_INCLUSIVE`) and `FunctionNeumannBC`; a step of `1e-6 t` before each jump |
| Time steps                  | `TimeSequenceStepper`, geometric from `1e-4` of the consolidation time                              |

MOOSE's column runs from the base (`z = 0`) to the top (`z = H`); the parser turns it into the spec's depth `x = H - z` and downward displacement `u = -disp_z`. With `alpha = 1` the Biot modulus is `phi / Kf`; for `alpha < 1` the skeleton compliance enters too, and the writer refuses values that no positive fluid modulus can give.

## Outputs

Every nodal value goes out as a `PointValue` postprocessor named `<field>_<index>` in one CSV file, so a run is parsed without a mesh reader. Points use `use_displaced_mesh = false`.

## New Problems

- Take every parameter, unit and range from the problem spec; write no numbers into the input by hand.
- Compare with an exact or manufactured solution before using the solver for data.
- Keep the direct solver (`-pc_type lu`) and tight nonlinear tolerances for small reference problems, so differences come from the discretisation, not the solve.
- Linear time and space interpolation between nodes and outputs is what the adapters return: pointwise derivative contracts then measure the interpolant (see `audit-multiphysics-coupling`).
