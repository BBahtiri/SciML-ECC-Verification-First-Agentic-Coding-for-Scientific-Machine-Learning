# Experiment Logging

- Give every run an immutable identifier and output directory.
- Store resolved configuration, seeds, code revision, dependencies, data identity, hardware, dtype, and device.
- Log raw and weighted objectives independently.
- Write metrics in a machine-readable format and preserve failure status.
- Associate checkpoints with preprocessing, architecture, optimizer, and selection criteria.
- Never overwrite a prior run or silently resume from an unrelated checkpoint.
