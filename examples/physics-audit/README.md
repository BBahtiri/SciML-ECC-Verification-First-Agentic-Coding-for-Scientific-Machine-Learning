# Physics Audit Checks

This fixture runs the scripts that ship with the physics audit, uncertainty, solver data and method choice skills, as an agent runs them after installing the `physics-ai-core` and `solver-data` profiles.

- `run-physics-audit`: the self-test seeds 15 defects whose validation error stays below 1%, so a plain error check passes them, and shows that the physics contracts catch every one while all correct models pass. Each seeded defect has a mutation case under `evals/cases`.
- `adapters/`: five black-box models for the two example specs of `formulate-physics-problem`. The exact ones pass the audit; a bar surrogate with an output bias, one that drops the end force and a thermoelastic surrogate that leaks stress through the coupling fail it.
- `quantify-uncertainty`: split and normalised conformal intervals reach their coverage, inputs outside the training data are flagged, and three common misuses are detected.
- `generate-solver-data` and `verify-solver-data`: a Latin hypercube sweep through the bar backend writes data with provenance hashes, the dataset checks pass, an edit after the sweep is caught, an extrapolation split holds out the top of the range, and the backend converges at second order.
- `choose-physics-ai-method` and `map-to-framework`: eight reference scenarios rank the agreed method first, and every method maps to frameworks with checked versions.

Run an audit by hand:

```bash
python ../../assets/skills/run-physics-audit/scripts/run_audit.py \
  --spec ../../assets/skills/formulate-physics-problem/references/example-axial-bar.json \
  --model adapters/bar_surrogate_with_bias.py
```

The scripts use the standard library only; the tests need `pytest` and the spec validator needs `jsonschema`. The FEniCSx convergence test runs only where `dolfinx` is installed and is skipped otherwise.

```bash
python -m pip install jsonschema pytest
python -m pytest
```
