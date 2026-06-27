# Minimal SciML Repository

This deliberately small fixture shows the structure SciML-ECC should discover:

- `src/data.py` creates a deterministic dataset;
- `src/model.py` defines a tiny surrogate;
- `src/train.py` fits and reports it;
- `tests/test_model.py` checks behavior;
- `configs/experiment.yaml` records the run inputs.

From this directory, initialize the core profile and ask the agent to run `/sciml:onboard`:

```bash
sciml-ecc init --profile core --yes
```

The example is not a recommended ML framework or solver. Its purpose is to make the agent workflow inspectable and inexpensive.
