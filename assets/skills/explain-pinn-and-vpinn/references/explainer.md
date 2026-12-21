# Physics-Informed and Variational Physics-Informed Networks, Derived

This explainer follows the eight-part structure used by every SciML-ECC explainer. The running example is the Poisson problem in one dimension with a manufactured solution, so every loss can be checked against a known answer.

## 1. Strong Form

$$
-u''(x) = f(x) \quad \text{on } (0, 1), \qquad u(0) = u(1) = 0
$$

| Symbol    | Meaning                 | Unit           | Validity                              |
| --------- | ----------------------- | -------------- | ------------------------------------- |
| `u`       | unknown field           | problem unit U | smooth enough for the residual used   |
| `f`       | source                  | U / length²    | here `pi^2 sin(pi x)`                 |
| `u_theta` | network or model output | U              | differentiable in `x` to order needed |
| `x_i`     | collocation points      | length         | inside (0, 1)                         |
| `v_k`     | test functions (VPINN)  | dimensionless  | vanish where `u` is prescribed        |

The manufactured solution is `u = sin(pi x)`, so `f = -u'' = pi^2 sin(pi x)`. In a dimensional problem, scale `x` by a length and `u` by a reference value first, so the loss terms have comparable size.

## 2. Derivation

**PINN.** Replace `u` by `u_theta` and penalise the strong residual at collocation points, plus the boundary conditions:

$$
\mathcal{L}_{\text{PINN}}(\theta) = \frac{1}{N}\sum_{i=1}^{N} \big(-u_\theta''(x_i) - f(x_i)\big)^2 + \lambda \big(u_\theta(0)^2 + u_\theta(1)^2\big)
$$

The boundary term is not optional. Every `u = sin(pi x) + a + b x` has zero PDE residual; only the boundary conditions fix `a = b = 0`. A hard ansatz removes the term by construction:

$$
u_\theta(x) = x (1 - x)\, g_\theta(x) \quad \Rightarrow \quad u_\theta(0) = u_\theta(1) = 0 \text{ for every } \theta.
$$

**VPINN.** Multiply by a test function and integrate by parts, as in the finite element method:

$$
\int_0^1 -u''\, v \, dx = \int_0^1 u'\, v' \, dx - \Big[u'\, v\Big]_0^1
$$

With test functions that vanish at both ends, such as `v_k = sin(k pi x)`, the boundary term drops out and the loss is the sum of squared weak residuals:

$$
R_k(\theta) = \int_0^1 u_\theta'\, v_k' \, dx - \int_0^1 f\, v_k \, dx, \qquad \mathcal{L}_{\text{VPINN}}(\theta) = \sum_{k=1}^{K} R_k(\theta)^2
$$

Only first derivatives of `u_theta` appear, so the network needs less smoothness and automatic differentiation is cheaper. Each `R_k` measures one component of the error: for `u = sin(pi x) + eps sin(m pi x)`, `R_k = eps (m pi)^2 / 2` when `k = m` and zero otherwise.

## 3. Symbolic Check

`scripts/check_derivation.py` verifies with SymPy: the manufactured source, that the strong residual vanishes at the exact solution, that the PDE residual alone leaves `a + b x` free, the hard ansatz, integration by parts, that sine tests vanish on the boundary, that the weak residuals vanish at the exact solution, the projection property of `R_k`, and that test functions which do not vanish on the boundary need the boundary term. Three mutations must be detected: a sign flip in the Laplacian, a dropped boundary term, and non-vanishing tests without the boundary term.

## 4. Algorithm

1. Nondimensionalise; choose collocation points (PINN) or test functions and a quadrature rule (VPINN).
2. Build `u_theta`, with a hard boundary ansatz where the geometry allows it.
3. Compute the derivatives with automatic differentiation: second derivatives for PINN, first for VPINN.
4. Assemble the loss. For VPINN, integrate with a quadrature rule that resolves the highest test frequency.
5. Minimise, usually Adam then L-BFGS. Watch each loss term separately, not only the total.
6. Verify against the manufactured solution, then against the physics contracts of the problem spec, before trusting the model on new data.

## 5. Assumptions and Limits

- PINN residuals need `u_theta` twice differentiable; activations such as ReLU have zero second derivative and fail silently. Use smooth activations.
- Loss terms with different units or magnitudes compete; weight or nondimensionalise them, and report each term.
- Spectral bias: networks learn low frequencies first, so sharp layers and high-frequency solutions converge slowly.
- Time-dependent problems can violate causality: the optimiser fits late times before early times are right. Causal weighting of the residual by time window helps.
- VPINN accuracy depends on the quadrature; too few points turn the loss into noise. `K` test functions resolve at most `K` modes.
- A small training loss does not prove a small error. Only a reference solution, a manufactured solution or a convergence study does.

## 6. Worked Reference Case

`scripts/reference_case.py` replaces the network with a model that is linear in its parameters, `u_theta = x (1 - x) sum_j theta_j P_j(2x - 1)` with Legendre polynomials, so both losses are minimised exactly by least squares. That separates what the losses mean from how an optimiser trains. With 2, 4, 6 and 8 basis functions, the PINN maximum error falls from about `2e-1` to about `2e-7` and the VPINN error from about `1e-1` to about `1e-7`. The script also checks the hard ansatz, the weak form with its boundary term, and three contracts (zero input, superposition, mirror symmetry), and catches a Laplacian sign flip (error near 2) and cosine tests without the boundary term (error near 0.8).

## 7. Map to Code

Search the person's repository and cite file and line for each:

- the model output and where the boundary ansatz or boundary loss is applied;
- the derivative calls (`torch.autograd.grad`, `jax.grad`, `jax.jacfwd`) and their order;
- the residual expression, term by term against the strong or weak form;
- the quadrature points and weights for VPINN;
- the weights between loss terms, and whether each term is logged.

## 8. Common Mistakes

| Mistake                                      | Symptom                                | Caught by                                                    |
| -------------------------------------------- | -------------------------------------- | ------------------------------------------------------------ |
| Sign flip in the Laplacian                   | Solution near `-u`, loss still small   | `laplacian-sign-flip` mutation, manufactured solution        |
| Boundary loss missing or weight near zero    | Solution off by `a + b x`              | `boundary-loss-is-needed` check, boundary-condition contract |
| Non-vanishing tests without boundary term    | Biased weak solution                   | `dropped-boundary-term-cosine-tests` mutation                |
| ReLU activation with a second-order residual | Residual identically zero, no learning | `pytorch-jax-autodiff` rule, derivative unit test            |
| Under-resolved quadrature                    | VPINN loss falls, error does not       | Quadrature refinement study                                  |
| Unscaled loss terms                          | One term dominates, others stall       | Per-term loss logging                                        |

## Three Depths

- **Intuition:** a PINN asks the network to satisfy the equation at many points; a VPINN asks it to satisfy the equation on average against a set of shapes, which is gentler and needs fewer derivatives.
- **Engineer:** sections 1 to 6 as written, with the reference case run and its numbers quoted.
- **Researcher:** VPINN as a Petrov-Galerkin method with a nonlinear trial space, the effect of quadrature and test space on stability, the neural tangent kernel view of spectral bias, and causal training for evolution equations.
