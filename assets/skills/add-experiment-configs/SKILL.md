---
name: add-experiment-configs
description: Add immutable, reproducible, config-driven scientific experiments with complete run metadata.
---

# Add Experiment Configs

## Procedure

1. Move scientific choices, paths, seeds, dtype, device, model, optimizer, and evaluation settings into validated configuration.
2. Resolve defaults before execution and write the resolved config to a unique run directory.
3. Record code revision, dependency versions, data identity, hardware, and deterministic settings.
4. Keep secrets and machine-local paths outside committed configs.
5. Write metrics as machine-readable records and checkpoints with preprocessing metadata.
6. Add a small deterministic smoke configuration.

## Required Evidence

A run must be reconstructable from its directory without consulting shell history.
