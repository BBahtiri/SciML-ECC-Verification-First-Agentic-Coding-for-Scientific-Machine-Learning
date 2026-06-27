# Minimal PINN Verification Fixture

This fixture represents the physics layer of a one-dimensional Poisson PINN:

```text
-u''(x) = pi^2 sin(pi x),  x in (0, 1)
u(0) = u(1) = 0
```

The manufactured solution is `u(x) = sin(pi x)`. The example intentionally omits a neural network and training loop: it demonstrates that the residual and boundary conditions should be verified independently before optimization.

```bash
sciml-ecc init --profile pinn --yes
python -m pytest
```

Ask the coding agent to run `/sciml:verify` and explain which sign error the perturbation test would detect.
