---
name: refactor-research-code
description: Refactor scientific research code into focused modules while preserving equations, results, and reproducibility.
---

# Refactor Research Code

## Procedure

1. Define the observable scientific baseline and record representative outputs.
2. Map responsibilities across data, model, physics, losses, training, evaluation, plotting, configs, and tests.
3. Move one responsibility at a time behind a narrow interface.
4. Keep equation code traceable and avoid simultaneous algorithm changes.
5. Run characterization and verification checks after every extraction.
6. Remove only duplication introduced or made unreachable by the refactor.

## Stop Conditions

Stop when baseline differences exceed the declared numerical tolerance or when an implicit assumption cannot be reconstructed.
