# Coupling Checks

Which contracts to write for a coupled problem, how each one is executed, and what the four worked specs in this folder show. Check names and arguments are in `run-physics-audit/references/checks.md`.

## What to Check for Each Coupling

| Question                                       | Contract                                                                                                                    | Check                                              | Catches                                                                                |
| ---------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------- | -------------------------------------------------------------------------------------- |
| Does each field satisfy its own balance law?   | one per field and region, in the mixed fields                                                                               | `residual-1d` or `flux-balance-1d` with `fields`   | a coupling term with the wrong sign or size                                            |
| Do the fields match at a material interface?   | the field and its flux, each side with its own material                                                                     | `interface-continuity` with `left`, `right`        | smeared interfaces, slip, a flux computed with one material                            |
| Does energy add up?                            | external work = change of free energy + dissipated energy                                                                   | `energy-balance`                                   | one-way couplings that should be two-way, wrong storage laws                           |
| Is the one-way direction really one way?       | the driving field does not change with the driven field's data                                                              | `uncoupled-limit` with `driver`                    | leaks, such as temperature that depends on the stiffness                               |
| Does switching the coupling off remove it?     | coupling coefficient zero gives no coupled response                                                                         | `uncoupled-limit` with `set` and `expect: 0`       | a surrogate that learned the coupled response from the load                            |
| Are the short-time and long-time limits right? | undrained and drained, adiabatic and isothermal, first peak                                                                 | `limit-value` with `fix`                           | wrong constants in the coupled storage or degradation                                  |
| Do waves cross the interface correctly?        | transmitted and reflected peaks from the impedances; a matched pair reflects nothing; nothing moves before the wave arrives | `limit-value` with `fix` on `t` (and a parameter)  | one-way (rigid-wall) coupling, the wrong density in the coupling, the wrong wave speed |
| Are internal variables admissible?             | damage in [0, 1], never heals, none in compression; stress bound                                                            | `bounds` with `monotone`, `fix` for reversed loads | healing, missing tension-compression split, undegraded stress                          |
| Does the coupled response respect time?        | the past does not depend on later loads                                                                                     | `causality`                                        | symmetric smoothing in time                                                            |
| Does a solver converge under refinement?       | successive differences shrink                                                                                               | `resolution-convergence`                           | split schemes that diverge, stalled refinement                                         |

Write the energy terms from the free energy, not from the code: stored energy as an integral of the free energy density, dissipation as a rate density, external power at the loaded points.

## Worked Specs

| Spec                          | Coupling                                                    | Contracts | Exact solution                                        |
| ----------------------------- | ----------------------------------------------------------- | --------- | ----------------------------------------------------- |
| `thermoelastic-bilayer.json`  | one-way thermo-mechanics, two materials, interface at `x=a` | 15        | piecewise quadratic temperature, uniform stress       |
| `terzaghi-consolidation.json` | two-way poro-mechanics (Biot), compressible constituents    | 15        | Fourier series, superposed in time for load histories |
| `phase-field-bar.json`        | two-way AT2 phase field, history field, tension split       | 10        | homogeneous damage `d = E eps^2 / (E eps^2 + Gc/l)`   |
| `acoustic-elastic-bar.json`   | two-way fluid-structure: acoustic fluid on an elastic bar   | 12        | every wave traced through its reflections             |

`scripts/coupled_problems.py` holds the exact solutions, a finite difference consolidation solver (monolithic or drained split), a finite element phase-field solver, a monolithic finite element fluid-structure solver (displacement in the bar, pressure in the fluid, Newmark) and the broken models.

## Planted Defects

| Defect                        | Problem         | What is wrong                                                                    | Caught by                                                    |
| ----------------------------- | --------------- | -------------------------------------------------------------------------------- | ------------------------------------------------------------ |
| `smeared-interface`           | bilayer         | one averaged conductivity for both layers                                        | heat balance in layer 1, interface heat flux                 |
| `thermal-strain-sign`         | bilayer         | thermal strain enters with the wrong sign                                        | equilibrium in layer 1, interface traction                   |
| `mechanics-leaks-into-heat`   | bilayer         | temperature depends on the stiffness (exact at nominal values)                   | temperature ignores stiffness, found by the search only      |
| `interface-slip`              | bilayer         | displacement jumps at the interface                                              | interface displacement                                       |
| `incompressible-constituents` | consolidation   | `M` and the storage term dropped                                                 | fluid mass balance, undrained response, energy balance       |
| `double-drainage`             | consolidation   | drains at both ends instead of one                                               | sealed base, undrained response                              |
| `biot-sign-error`             | consolidation   | pore pressure added to the effective stress                                      | total stress equilibrium, fluid mass balance                 |
| `damage-heals`                | phase field     | damage driven by the current energy, not its history                             | damage bounded and irreversible                              |
| `damage-in-compression`       | phase field     | no tension-compression split                                                     | no damage in compression                                     |
| `undegraded-stress`           | phase field     | damage computed but the stress not degraded                                      | strength bound                                               |
| `rigid-wall-fluid`            | fluid-structure | the fluid reflects off a rigid wall; the bar never pushes back                   | interface kinematics, transmitted stress, reflected pressure |
| `traction-sign-error`         | fluid-structure | the pressure pulls the bar: `sigma = +p` at the interface                        | interface traction, energy balance                           |
| `density-in-kinematics`       | fluid-structure | `p_x = -rho_s u_tt` instead of `-rho_f u_tt`                                     | interface kinematics, transmitted stress                     |
| `young-modulus-waves`         | fluid-structure | Young's modulus where the confined bar needs `E (1 - nu) / ((1 + nu)(1 - 2 nu))` | transmitted stress, energy balance                           |
| `backward-euler-damping`      | fluid-structure | implicit Euler instead of Newmark: numerical damping                             | transmitted stress, energy balance                           |

## Split Schemes

The finite difference consolidation solver shows the textbook result: a drained split (mechanics with the old pressure, flow with the new strain, once per step) converges when the coupling strength `tau = alpha^2 M / Kv` is below one and diverges above it. At the nominal `tau = 5` it fails the energy balance and the grid convergence; the monolithic solver passes them. A pass of zero-input, superposition or causality says nothing about stability: the diverging split passes all three, because it is linear and causal.

## Discrete Solvers

The finite difference solver returns a piecewise-linear interpolant between nodes. Three consolidation contracts take pointwise derivatives of it (sealed base, total stress equilibrium, fluid mass balance) and measure the interpolant: `p_xx` is zero inside every cell. The self-test checks the solver against the exact series instead, with a largest pressure error of 0.2% of `p0`, and audits it on the other twelve contracts.

The finite element fluid-structure solver puts 40 elements over the length a wave covers during the pulse, in each medium, and steps at half the smaller element transit time. Inside the bar and in the fluid it is within 0.5% of the exact waves at 80 elements per pulse length and converges at second order. Its stress is one value per element, so at the free end it returns the first element's stress, half an element away: the free-end contract measures that and does not decide. The self-test audits it on the other eleven contracts with a short search (four samples per contract, since each sample is a run).

## Tolerances

The reference models pass with margins of at least two orders of magnitude, except the energy balances: consolidation at `5.7e-4` (tolerance `5e-3`, set by the trapezoidal rule over 61 geometric times), the phase-field bar at `8.4e-6` (tolerance `1e-4`, 400 times with the path corners between time points) and the acoustic-elastic bar at `2.8e-3` (tolerance `1e-2`, 201 times, about 15 per pulse). The wave contracts allow 1% to 2% because a discrete solver's pulse is dispersed by that much at 40 elements per pulse length; the planted wave defects miss by 4% or more. Keep that margin when tightening a tolerance for a better model.
