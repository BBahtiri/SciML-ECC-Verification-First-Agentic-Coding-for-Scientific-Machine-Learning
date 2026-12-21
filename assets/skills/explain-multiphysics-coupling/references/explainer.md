# Multiphysics Coupling, Derived

This explainer follows the eight-part structure used by every SciML-ECC explainer. The running example is one-dimensional Biot consolidation: a saturated layer that carries a load partly with its skeleton and partly with its pore fluid. It is the smallest problem where the two fields push on each other both ways, and the classic test for coupling schemes. The same questions apply to thermo-mechanics (temperature and displacement) and phase-field fracture (damage and displacement). A second model problem, after the eight parts, covers fluid-structure coupling, where split solvers fail for a different reason: the added mass of the fluid.

## 1. Strong Form

A layer `0 <= x <= H`, drained at the top `x = 0`, sealed and fixed at the base `x = H`, loaded at the top by `q` from `t = 0`. With strain `eps = u_x` (negative in compression) and total stress `sigma = Kv eps - alpha p`:

$$
\frac{\partial \sigma}{\partial x} = 0, \qquad \frac{1}{M}\frac{\partial p}{\partial t} + \alpha \frac{\partial \varepsilon}{\partial t} - \kappa \frac{\partial^2 p}{\partial x^2} = 0
$$

$$
p(0, t) = 0, \qquad p_x(H, t) = 0, \qquad u(H, t) = 0, \qquad \sigma(0, t) = -q
$$

| Symbol  | Meaning                                          | Unit         | Validity                                      |
| ------- | ------------------------------------------------ | ------------ | --------------------------------------------- |
| `u`     | displacement, positive downward                  | m            | small strains, linear skeleton                |
| `p`     | pore pressure above the initial state            | Pa           | single-phase, saturated                       |
| `Kv`    | constrained (oedometric) modulus of the skeleton | Pa           | drained, laterally confined                   |
| `M`     | Biot modulus                                     | Pa           | `1/M = 0` for incompressible grains and fluid |
| `alpha` | Biot coefficient                                 | 1            | `0 < alpha <= 1`                              |
| `kappa` | mobility, permeability over viscosity            | m^2 / (Pa s) | Darcy flow                                    |
| `q`     | load on the top                                  | Pa           | applied at `t = 0`, then held                 |
| `tau`   | coupling strength `alpha^2 M / Kv`               | 1            | sets the stability of split schemes           |

## 2. Derivation

**Elimination.** In one dimension the total stress is the load everywhere, so `eps = (alpha p - q) / Kv`. Putting it into the fluid mass balance gives one diffusion equation for the pressure:

$$
S\, p_t - \kappa\, p_{xx} = \frac{\alpha}{K_v}\, q_t, \qquad S = \frac{1}{M} + \frac{\alpha^2}{K_v}, \qquad c_v = \frac{\kappa}{S} = \frac{\kappa M K_v}{K_v + \alpha^2 M}
$$

The term `alpha^2 / Kv` in the storage `S` is the coupling: the skeleton gives way as the fluid drains, so the layer stores more fluid per pressure than the fluid alone. Dropping it (a flow model that ignores the skeleton) makes consolidation `1 + tau` times too fast.

**Undrained response.** At the instant of loading no fluid has moved, so the fluid content `zeta = p / M + alpha eps` is still zero:

$$
p_0 = \frac{\alpha M q}{K_v + \alpha^2 M}
$$

With incompressible constituents (`1/M = 0`) this becomes `q / alpha`; using that formula for a finite `M` overestimates `p0`.

**Exact solution.** With `p = p0` inside the layer at `t = 0+`, the modes `sin(lambda_m x) exp(-lambda_m^2 cv t)` with `lambda_m = (2m + 1) pi / (2H)` satisfy the drained top and the sealed base, and

$$
p(x, t) = \sum_{m \ge 0} \frac{4 p_0}{(2m + 1)\pi} \sin(\lambda_m x)\, e^{-\lambda_m^2 c_v t}
$$

The settlement grows from `(q - alpha p0) H / Kv` to `q H / Kv`; the consolidation time is `Tc = H^2 / cv`.

**Energy.** Multiply the equilibrium by `u_t` and the mass balance by `p`. With `R` the mass-balance residual,

$$
\partial_t\Big(\tfrac12 K_v \varepsilon^2 + \tfrac{p^2}{2M}\Big) + \kappa p_x^2 = \partial_x\big(\sigma u_t + \kappa p\, p_x\big) - u_t\, \sigma_x + p\, R
$$

Integrated over the layer with the boundary conditions: the work of the load `q u_t(0)` equals the rate of stored energy plus the Darcy dissipation `kappa p_x^2`. Every coupled scheme should be judged against this balance.

**Split schemes.** Monolithic solvers solve both fields at once. Split (staggered, sequential) solvers alternate between a mechanics solve and a flow solve, and sweep until the fields stop changing. For one Fourier mode with `c = kappa dt lambda^2`, the error after a sweep is the error before it times a factor:

- **Drained split** (mechanics with the old pressure, then flow with the new strain):

$$
\rho_{\text{drained}} = -\frac{\alpha^2 M}{K_v (1 + c M)}
$$

The smoothest mode (`c -> 0`) has `|rho| = tau`, so the sweeps converge only for `tau < 1`, whatever the time step. At the loading step itself (`dt = 0`) every mode has `|rho| = tau`.

- **Fixed-stress split** (flow first, holding the total stress, which adds `L (p^(k+1) - p^k)` with `L = alpha^2 / Kv` to the flow equation, then mechanics):

$$
\rho_{\text{fixed-stress}} = \frac{L - \alpha^2 / K_v}{1/M + L + c}
$$

In one dimension the total stress really is fixed, so `rho = 0`: one sweep gives the monolithic answer. In two and three dimensions the mechanics does not respond exactly as `L` predicts; with `L` based on the drained bulk modulus the sweep is still a contraction for any coupling strength (Kim, Tchelepi and Juanes 2011; Mikelić and Wheeler 2013). Without the `L` term the flow-first split is the fixed-strain split, and it diverges for `tau > 1` like the drained split.

## 3. Symbolic Check

`scripts/check_derivation.py` checks with SymPy: the undrained pressure; the elimination to one pressure equation and `cv`; that the Terzaghi modes satisfy the equation and both boundary conditions; the Fourier coefficients `4 p0 / ((2m + 1) pi)`; the local energy identity for arbitrary `u(x, t)` and `p(x, t)`; the drained-split factor and its stability exactly for `tau < 1`; fixed-stress exactness in one dimension; and contraction for a larger `L` at `tau = 5` and `50`. Four mutations must be detected: the drained split claimed stable at `tau = 5`, fixed-stress without its stabilisation term, a flow equation with storage `1/M` only, and the incompressible undrained pressure used with a finite `M`.

## 4. Algorithm

Backward Euler, finite differences, per time step from `(p_n, eps_n)` to `(p_{n+1}, eps_{n+1})`:

**Monolithic:**

1. Solve `S (p_{n+1} - p_n) - dt kappa D2 p_{n+1} = alpha (q_{n+1} - q_n) / Kv` (one tridiagonal solve in 1-D, a block system in general).
2. Recover `eps_{n+1} = (alpha p_{n+1} - q_{n+1}) / Kv` and the displacement.

**Fixed-stress split**, sweeps `k = 0, 1, ...` from `p^0 = p_n` and `eps^0` from the new load and the old pressure:

1. Flow: `(1/M + L) p^(k+1) - dt kappa D2 p^(k+1) = p_n / M - alpha (eps^k - eps_n) + L p^k`.
2. Mechanics: solve the equilibrium with `p^(k+1)` for `eps^(k+1)`.
3. Stop when `max |p^(k+1) - p^k|` is below a tolerance relative to `p0`; report the number of sweeps.

**Drained split:** the same sweeps with mechanics first (old pressure) and the flow without `L`. Use it only when `tau < 1` and report `tau`.

## 5. Assumptions and Limits

- One dimension with a laterally confined skeleton: the total stress equals the load. In 2-D and 3-D the mean stress varies, the fixed-stress split needs several sweeps and `L` must be chosen from the drained bulk modulus.
- Linear skeleton and constant permeability. Nonlinear laws need the sweeps inside a Newton loop, or a monolithic Newton solve.
- The load is applied instantaneously. The undrained step is the hardest for a split: no flow means no damping of the sweep error.
- Backward Euler is first order and dissipative: the computed work exceeds stored plus dissipated energy by a numerical dissipation that falls with the time step. The pressure jump at the drained top at `t = 0+` slows that fall to about half order.
- The same structure appears in thermo-elasticity (temperature in the role of pressure, the thermal expansion in the role of `alpha`; the isothermal split is only conditionally stable, the adiabatic split is unconditionally stable, Armero and Simo 1992) and in phase-field fracture (alternate minimisation in displacement and damage, with an irreversibility constraint).

## 6. Worked Reference Case

`scripts/reference_case.py` solves the layer with `H = 1 m`, `Kv = 1e7 Pa`, `M = 5e7 Pa`, `alpha = 1`, `kappa = 1e-9 m^2/(Pa s)`, `q = 1e5 Pa`, so `tau = 5`, `p0 = 83.3 kPa` and `Tc = 120 s`, on 100 cells. At `t = 0.2 Tc` the monolithic pressure error falls from `0.42%` to `0.052%` of `p0` as the time steps go from 25 to 200, at rate 1.0. The fixed-stress split reproduces the monolithic result to `4e-15` after one sweep per step (a second sweep confirms it). At `tau = 1/2` the drained split converges in at most 42 sweeps per step; at `tau = 5` it diverges at the loading step. Power iteration on the sweep operator gives spectral radii `0.5`, `0.496` and `4.86` for the loading step, a flow step at `tau = 1/2` and a flow step at `tau = 5`, equal to `tau / (1 + kappa dt mu_1 M)` to ten digits, with `mu_1` the smoothest discrete mode; the fixed-stress radius is zero. Over one `Tc` the work exceeds stored plus dissipated energy by `4.6%`, `3.2%` and `2.2%` with 50, 100 and 200 steps. The undrained, drained and zero-input contracts hold. Both seeded mistakes are caught: fixed-stress without `L` diverges, and a flow equation without the skeleton gets the settlement wrong by 71%.

`audit-multiphysics-coupling` audits the same problem as a model, with fifteen contracts, and a finite difference solver whose drained split fails the energy balance and the grid convergence at `tau = 5`.

## 7. Map to Code

Search the person's repository and cite file and line for each:

- which fields are solved together and which in sequence, and the order of the solves in each sweep;
- the stabilisation term of a fixed-stress split and the modulus it uses;
- the sweep tolerance, the maximum number of sweeps and what happens when it is reached (a silent continue is a bug);
- the coupling terms in both equations, with their signs: `alpha eps_t` in the flow, `alpha p` in the stress;
- the storage law, and whether `M` or the incompressible limit is used;
- for a learned surrogate: whether all fields come from one network or several, and how the loss weights the coupling terms (see `diagnose-coupled-loss-scaling`).

## 8. Common Mistakes

| Mistake                                           | Symptom                                             | Caught by                                                   |
| ------------------------------------------------- | --------------------------------------------------- | ----------------------------------------------------------- |
| Drained split with strong coupling                | Sweeps diverge, worst at the loading step           | `drained-split-claimed-stable-for-strong-coupling` mutation |
| Fixed-stress without the stabilisation term       | Same divergence as the drained split                | `fixed-stress-without-stabilisation` mutation               |
| Flow that ignores the skeleton (one-way coupling) | Consolidation `1 + tau` times too fast              | `one-way-coupling-storage`, `flow-ignores-skeleton`         |
| Incompressible formulas with a finite `M`         | Initial pressure too high                           | `incompressible-undrained-pressure` mutation                |
| One sweep per step reported as converged          | Results depend on the time step and the sweep order | sweep count in the reference case, energy balance           |
| Energy balance not checked                        | Splits that create energy go unnoticed              | `energy-balance` contract in `audit-multiphysics-coupling`  |
| Partitioned FSI with a heavy fluid                | Sweeps diverge, and worse with smaller steps        | `small-step-claimed-to-cure-added-mass` mutation            |
| Fluid load ignored in the structure solve         | Period too short, wrong response amplitude          | `added-mass-dropped` mutation                               |

## Second Model Problem: the Added-Mass Effect

**Strong form.** A piston of mass `m_s` on a spring `k` closes a rigid tube of area `A`. The tube holds an incompressible, inviscid fluid of density `rho_f` over a length `L_f`, and a pressure step `P0` acts at the far end. The fluid moves as one slug with the piston, so the pressure on the piston is `P0 - rho_f L_f x_tt`:

$$
m_s\, \ddot x + k x = A \big(P_0 - \rho_f L_f\, \ddot x\big) \quad\Longrightarrow\quad (m_s + m_a)\, \ddot x + k x = A P_0, \qquad m_a = \rho_f A L_f
$$

The fluid adds the mass `m_a` of the column to the structure. The exact response is `x = (A P0 / k)(1 - cos(w t))` with `w = sqrt(k / (m_s + m_a))`.

**Sweep factor.** A Dirichlet-Neumann split gives the fluid the piston's acceleration and gives the piston the fluid's load, and sweeps. With Newmark's average acceleration (`beta = 1/4`) the piston's acceleration is `(A p - k x_pred) / (m_s + beta dt^2 k)`. An error `e` in the acceleration sent to the fluid comes back as

$$
e^{(k+1)} = -\frac{m_a}{m_s + \beta\, \Delta t^2 k}\; e^{(k)}
$$

As `dt -> 0` the factor tends to `-m_a / m_s`. So the sweeps diverge when the fluid column is heavier than the structure, and a smaller time step makes them diverge faster, the opposite of what most people expect (Causin, Gerbeau and Nobile 2005). A light structure in a dense fluid, such as a blood vessel wall in blood or a thin panel in water, is the hard case.

**Relaxation.** Relaxing the update, `a^(k+1) = a^k + omega (a~ - a^k)`, gives the factor `1 - omega (m_eff + m_a) / m_eff` with `m_eff = m_s + beta dt^2 k`. It converges for `0 < omega < 2 m_eff / (m_eff + m_a)`, and `omega = m_eff / (m_eff + m_a)` converges in one sweep. Aitken's dynamic factor estimates that optimum from the last two residuals, and for a linear sweep it is exact after one estimate (Küttler and Wall 2008). An explicitly staggered scheme, one sweep per step with the last acceleration, has no such cure: it is unstable whenever `m_a > m_s + beta dt^2 k`, so refining the step cannot save it.

**Symbolic check.** `scripts/check_derivation.py` also derives the added mass of the column, the sweep factor, that the sweeps' fixed point is the monolithic step, the convergence condition `m_a < m_s + beta dt^2 k`, the relaxation bound and optimum, that Aitken's factor is exact for a linear sweep, and the coupled frequency. Two more mutations must be detected: a smaller step claimed to cure the added mass, and the fluid load dropped from the structure.

**Reference case.** `scripts/added_mass_case.py` takes `m_s = 10 kg`, `k = 1e5 N/m`, `A = 0.01 m^2`, `rho_f = 1000 kg/m^3` and `L_f = 2 m`, so `m_a / m_s = 2`. The monolithic step converges at order 2.0 and conserves energy to `3e-15`. The measured sweep factors match the formula to 15 digits: `-1.9985` at the case's step and `-1.99999` at a tenth of it. With `L_f = 0.5 m` (`m_a / m_s = 1/2`) the sweeps reach the monolithic answer in 45 sweeps; at `m_a / m_s = 2` they diverge. Aitken's relaxation converges in 3 sweeps, and the optimal fixed factor `0.3335` in one. The explicitly staggered scheme grows to `1.7e6` times the static displacement at `m_a / m_s = 2` and stays bounded at `1/2`. A relaxation of `0.80`, above the bound `0.667`, is caught.

**Map to code.** In a partitioned FSI code, find which side takes the Dirichlet data and which the Neumann data, whether the fluid load is evaluated at the new or the old structure state, the relaxation (fixed or Aitken, its first value and its bounds), the sweep tolerance, and the added-mass ratio of the person's problem. A monolithic or a Robin-Robin coupling avoids the problem altogether.

`audit-multiphysics-coupling` audits a wave version of the same interface as a model: a pressure pulse in a fluid column that crosses into an elastic bar, with exact transmitted and reflected amplitudes, an interface-traction and an interface-kinematics contract, and an energy balance.

## Three Depths

- **Intuition:** the load first squeezes the water, then the water leaks out and the skeleton takes over. A split solver passes the load back and forth between the two; if the water's answer is more than the skeleton's question, every pass grows.
- **Engineer:** sections 1 to 6 as written, with the reference case run and its numbers quoted.
- **Researcher:** contraction of the fixed-stress iteration in energy norms and optimal stabilisation, undrained and fixed-strain splits, Biot systems as saddle-point problems and inf-sup stable pressure-displacement pairs, splits for thermo-poro-mechanics and for alternate minimisation in phase-field fracture, added-mass instability of partitioned fluid-structure schemes and Robin-Robin or quasi-Newton couplings that remove it.
