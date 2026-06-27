# Reproducibility

Every reported experiment must make the following recoverable:

- immutable or copied configuration;
- code version and dirty-worktree state;
- dependency lock or environment export;
- dataset identity, version, split, and preprocessing;
- all relevant seeds and deterministic settings;
- hardware, dtype, and device count;
- model architecture and parameter count;
- optimizer, scheduler, stopping rule, and checkpoint selection;
- per-term metrics and final evaluation metrics;
- checkpoint metadata and artifact paths;
- known nondeterministic operations and limitations.

Write each run to a unique output directory. Do not silently reuse checkpoints or overwrite prior results. Compare stochastic methods across enough seeds for the stated claim and report dispersion, not only the best run.
