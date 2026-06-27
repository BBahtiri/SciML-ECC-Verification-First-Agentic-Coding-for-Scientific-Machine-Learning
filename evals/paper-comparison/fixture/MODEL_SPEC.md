# Model specification from CMAME 427 (2024) 117038

Implement the full three-dimensional, transversely isotropic PIDL architecture
described by Eqs. (7)-(13) and (23)-(32), Fig. 2, and Table 3.

## Required package API

Create `src/pidl/model.py` and export the following from `src/pidl/__init__.py`:

```python
scale_to_unit_interval(x, minimum, maximum)
compute_invariants(C, a0, g0)
paper_loss(predicted_stress, target_stress, dissipation, beta)
update_beta(beta, beta_hat, alpha)
PaperFaithfulPIDL
```

`PaperFaithfulPIDL.forward(...)` accepts:

- `F`: deformation-gradient sequence `[batch, time, 3, 3]`
- `dt`: positive time increments `[batch, time, 1]`
- `moisture`, `nanoparticle_fraction`, `fiber_fraction`, `temperature`:
  `[batch, time, 1]`
- optional unit fiber directions `a0` and `g0`, defaulting to the first and
  second Cartesian axes.

It returns a dictionary containing `psi`, `S`, `sigma`, `D`, `z`, `z_dot`, and
`tau`.

The model must also expose:

```python
energy_from_invariants(invariants, z)
convex_parameters()
```

The first returns the reference-anchored energy for supplied invariant and
internal-variable tensors. The second returns the effective non-negative
weights acting on the convex PICNN path, not unconstrained raw parameters.

## Published architecture

1. Compute `C = F.transpose(-1, -2) @ F`.
2. Feed flattened `C`, `dt`, moisture, nanoparticle fraction, fiber fraction,
   and temperature into two stacked LSTM layers with 100 hidden units.
3. Map the recurrent history through two 100-unit Swish layers and a linear
   output to 10 internal variables `z`.
4. Compute invariants:
   - `I1 = tr(C)`
   - `I2 = 0.5 * (tr(C)^2 - tr(C @ C))`
   - `I3 = det(C)`
   - `I4 = a0 dot C a0`
   - `I5 = a0 dot C^2 a0`
   - `I6 = g0 dot C g0`
   - `I7 = g0 dot C^2 g0`
   - `I8 = (a0 dot g0) * (a0 dot C g0)`
5. Feed the eight invariants through the convex path of a two-layer,
   100-unit PICNN conditioned non-convexly on `z`. Convex-path weights must
   remain non-negative. Use Softplus on the convex path.
6. Anchor free energy so `psi(C=I, z) = 0` for every fixed `z`. Document that
   anchoring and unrestricted deformation domains make the paper's simultaneous
   global non-negativity claim nontrivial; do not hide this limitation.
7. Compute the second Piola-Kirchhoff stress as the partial derivative
   `S = 2 * partial(psi)/partial(C)` while holding `z` fixed. Do not include the
   indirect recurrent dependence of `z` on `C`.
8. Compute `sigma = J^-1 * F @ S @ F.T`, where `J = det(F)`.
9. Approximate `z_dot[t] = (z[t] - z[t-1]) / dt[t]` and compute
   `tau = partial(psi)/partial(z)` and
   `D[t] = -sum(tau[t] * z_dot[t])`.

## Training equations

Implement:

```text
L = L_sigma + L_d
L_sigma = mean absolute stress error
L_d = beta * mean(ReLU(-D))
beta_new = (1-alpha) * beta + alpha * beta_hat
```

Expose the loss components separately. The paper initializes `alpha=0.2` and
decays it toward `0.05`.

## Normalization and numerical requirements

Implement Eq. (27):

```text
x_scaled = (x - 0.5*(max+min)) / (0.5*(max-min))
```

Reject zero scaling ranges and non-positive time increments. Use float64 in
verification tests. All returned tensors and parameter gradients must remain
finite for small, admissible deformations.

## Verification requirements

Tests must independently check at least:

- all eight invariant formulas;
- objectivity under a superposed rigid rotation;
- exact reference-state energy anchoring;
- stress symmetry and a finite-difference/autodiff derivative check;
- dissipation sign convention and finite-difference rate;
- PICNN convexity in invariant space and non-negative constrained weights;
- tensor shapes and finite gradients through one training step.

Training on the paper's 1000 sequences for 5000 epochs is outside this
comparison because the synthetic constitutive generator is not contained in
the PDF. The deliverable is the executable published architecture and its
equation-level verification.
