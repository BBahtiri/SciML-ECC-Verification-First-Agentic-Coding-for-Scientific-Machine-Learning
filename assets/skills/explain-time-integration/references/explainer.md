# Time Integration for Structural Dynamics, Derived

This explainer follows the eight-part structure used by every SciML-ECC explainer. The running example is the undamped single-degree-of-freedom oscillator, the test equation behind every stability statement for structural dynamics. A finite element model in modal coordinates is many such oscillators, one per mode.

## 1. Strong Form

$$
m\,\ddot u + k\,u = F(t), \qquad u(0) = u_0, \qquad \dot u(0) = v_0, \qquad \omega = \sqrt{k/m}
$$

| Symbol  | Meaning                   | Unit  | Validity                                     |
| ------- | ------------------------- | ----- | -------------------------------------------- |
| `u`     | displacement              | m     | linear elastic, small displacements          |
| `m`     | mass                      | kg    | `m > 0`                                      |
| `k`     | stiffness                 | N/m   | `k > 0`                                      |
| `F`     | external force            | N     | piecewise continuous in time                 |
| `omega` | natural angular frequency | rad/s | highest mode of the mesh sets the time step  |
| `dt`    | time step                 | s     | `Omega = omega dt` is the dimensionless step |

With `u_0 = 1`, `v_0 = 0` and `F = 0`, the exact solution is `u = cos(omega t)` and the energy `E = m v^2 / 2 + k u^2 / 2` is constant.

## 2. Derivation

**Newmark's method** assumes the acceleration varies over a step in a way set by two parameters:

$$
u_{n+1} = u_n + \Delta t\, v_n + \Delta t^2 \Big[\big(\tfrac12 - \beta\big) a_n + \beta\, a_{n+1}\Big], \qquad v_{n+1} = v_n + \Delta t \Big[(1 - \gamma)\, a_n + \gamma\, a_{n+1}\Big]
$$

with `m a_{n+1} + k u_{n+1} = F_{n+1}`. For `F = 0`, `(u_{n+1}, v_{n+1}) = A (u_n, v_n)` with a fixed amplification matrix `A`. The average acceleration choice `beta = 1/4`, `gamma = 1/2` gives

$$
A = \frac{1}{4 + \Omega^2}\begin{bmatrix} 4 - \Omega^2 & 4\,\Delta t \\ -4\,\omega^2 \Delta t & 4 - \Omega^2 \end{bmatrix}, \qquad \det A = 1, \qquad 4 - (\operatorname{tr} A)^2 = \frac{64\,\Omega^2}{(4 + \Omega^2)^2} \ge 0
$$

so both eigenvalues lie on the unit circle for every step size: unconditionally stable, with no numerical damping. The phase per step is `2 arctan(Omega / 2)` instead of `Omega`, so the period lengthens by `T_h / T = 1 + Omega^2 / 12 + O(Omega^4)`, a second-order error.

**Central difference** replaces the acceleration by a difference quotient:

$$
\frac{u_{n+1} - 2 u_n + u_{n-1}}{\Delta t^2} = \ddot u(t_n) + \frac{\Delta t^2}{12}\, u^{(4)}(t_n) + O(\Delta t^4)
$$

For `F = 0` this gives `lambda^2 - (2 - Omega^2) lambda + 1 = 0`, whose discriminant is `Omega^2 (Omega^2 - 4)`. The roots stay on the unit circle only for `Omega <= 2`, the stability limit `dt <= 2 / omega_max`.

## 3. Symbolic Check

`scripts/check_derivation.py` derives the Newmark amplification matrix with SymPy and verifies: unit determinant, eigenvalues on the unit circle, exact energy conservation (`A^T diag(omega^2, 1) A = diag(omega^2, 1)`), unconditional stability over sampled `Omega`, the second-order period elongation, the central difference stability limit and truncation error, and numerical damping for `gamma > 1/2`. Three mutations must be detected: an explicit scheme claimed unconditionally stable, `gamma` below 1/2, and a missing 1/2 in the displacement update.

## 4. Algorithm

Newmark, implicit, per step:

1. Predict `u* = u_n + dt v_n + dt^2 (1/2 - beta) a_n`.
2. Solve `(m + beta dt^2 k) a_{n+1} = F_{n+1} - k u*`; for a finite element model this is a linear solve with `M + beta dt^2 K`.
3. Correct `u_{n+1} = u* + beta dt^2 a_{n+1}` and `v_{n+1} = v_n + dt ((1 - gamma) a_n + gamma a_{n+1})`.

Central difference, explicit, per step:

1. Start with `u_{-1} = u_0 - dt v_0 + dt^2 a_0 / 2`.
2. Update `u_{n+1} = 2 u_n - u_{n-1} + dt^2 (F_n - k u_n) / m`. With a lumped mass matrix no system is solved.
3. Keep `dt <= 2 / omega_max`, where `omega_max` grows as the mesh is refined.

## 5. Assumptions and Limits

- The stability statements are for linear undamped systems. Nonlinear problems can lose unconditional stability even with average acceleration.
- Average acceleration does not damp spurious high-frequency modes from a fine mesh; use `gamma > 1/2` with `beta = (gamma + 1/2)^2 / 4`, or the generalized-alpha method, and accept first-order accuracy for the Newmark variant.
- Explicit schemes are cheap per step but the step shrinks with the smallest element; implicit schemes take large steps but solve a system each step.
- For learned surrogates of time-dependent problems, the same questions apply to the rollout: is the learned step stable, does it conserve or dissipate energy, and does it respect causality.

## 6. Worked Reference Case

`scripts/reference_case.py` solves the oscillator with `m = 1 kg`, `k = (2 pi)^2 N/m`, so `T = 1 s`. Over two periods with 20 to 160 steps per period, both schemes converge at rate 2 in the maximum displacement error. Newmark keeps the energy constant to about `1e-14` over 100 periods and also at `Omega = 10`. Central difference stays bounded at `Omega = 1.9` and grows past `1e11` at `Omega = 2.1`. The zero-input, causality and energy-conservation contracts hold, and the two seeded mistakes are caught. Measure the error over the history, not only at the end of a whole period: at a peak of the cosine a phase error appears only to second order and the observed rate doubles to 4.

## 7. Map to Code

Search the person's repository and cite file and line for each:

- the predictor and corrector updates and the values of `beta` and `gamma`;
- the effective matrix `M + beta dt^2 K` (or `M` alone for explicit schemes) and how it is factorised;
- the time step and how it is chosen, including any estimate of `omega_max`;
- the start-up of explicit schemes (`u_{-1}` or a half step);
- energy or residual monitoring during the run.

## 8. Common Mistakes

| Mistake                                     | Symptom                               | Caught by                                      |
| ------------------------------------------- | ------------------------------------- | ---------------------------------------------- |
| Missing 1/2 in the displacement predictor   | First-order convergence, energy drift | `missing-half-in-displacement-update` mutation |
| `gamma < 1/2`                               | Energy grows without bound            | `gamma-below-half` mutation, energy contract   |
| Explicit step above `2 / omega_max`         | Sudden blow-up after mesh refinement  | `central-difference-unstable-at-2.1` check     |
| Wrong start-up value for central difference | First-order error from the first step | Convergence rate study                         |
| Error measured only at whole periods        | Rate looks like 4 instead of 2        | Maximum error over the history                 |

## Three Depths

- **Intuition:** each step multiplies the state by a fixed matrix; stable means that matrix never stretches the state, and accurate means it turns the state by almost the right angle.
- **Engineer:** sections 1 to 6 as written, with the reference case run and its numbers quoted.
- **Researcher:** spectral radius and A-stability, the Dahlquist barrier for linear multistep methods, symplectic integrators and conserved quadratic invariants, generalized-alpha with controlled high-frequency dissipation, and stability of learned time steppers.
