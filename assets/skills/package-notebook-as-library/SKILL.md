---
name: package-notebook-as-library
description: Convert notebook-heavy scientific workflows into testable packages without changing scientific behavior.
---

# Package Notebook as Library

## Procedure

1. Inventory notebook responsibilities, hidden state, execution order, inputs, and outputs.
2. Freeze representative outputs and metrics as characterization tests.
3. Extract pure data, physics, model, loss, training, evaluation, and plotting functions.
4. Add validated configs and thin scripts; keep notebooks as examples.
5. Remove hidden path and kernel-state dependencies.
6. Compare extracted results against the characterization baseline.

## Required Output

Package structure, configs, scripts, tests, examples, migration notes, and documented numerical differences.
