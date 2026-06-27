# Nonlinear elastic material

The uniaxial constitutive law is

```text
stress(strain) = modulus * strain + cubic_modulus * strain^3
```

`algorithmic_tangent` is supplied to a Newton solver and must be consistent
with the stress update.

Run the public checks with:

```bash
python -m unittest discover -s tests
```
