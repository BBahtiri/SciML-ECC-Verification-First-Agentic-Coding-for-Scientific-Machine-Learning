# Physics AI Explainer Checks

This fixture runs the scripts that ship with the physics AI skills, exactly as an agent runs them after installing the `math-tutor` profile:

- `explain-fem`, `explain-pinn-and-vpinn` and `explain-time-integration`: every symbolic check passes, every seeded mistake is detected, and every reference case passes its checks and contracts.
- `formulate-physics-problem`: both example specs validate, and specs with a broken contract or a missing coupling block are rejected.

The symbolic checks need SymPy and the spec validator needs `jsonschema`; the reference cases use the standard library only.

```bash
python -m pip install sympy jsonschema pytest
python -m pytest
```
