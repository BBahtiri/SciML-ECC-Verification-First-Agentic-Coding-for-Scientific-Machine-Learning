# Poisson residual

The model uses the one-dimensional problem

```text
-u''(x) = pi^2 sin(pi x),  x in (0, 1)
u(0) = u(1) = 0
```

The manufactured solution is `u(x) = sin(pi x)`.

Run the public checks with:

```bash
python -m unittest discover -s tests
```
