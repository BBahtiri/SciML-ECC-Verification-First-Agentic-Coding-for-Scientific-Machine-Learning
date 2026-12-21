---
name: map-to-framework
description: Map a chosen Physics AI method to FEniCSx, PhysicsNeMo, neuraloperator, DeepXDE, PyTorch, JAX or scikit-learn, check what is installed and which versions, and hand over to NVIDIA's PhysicsNeMo skills where they apply.
---

# Map to Framework

Use after `choose-physics-ai-method`, before writing model code, and when a version change breaks an entry point.

## Procedure

1. Take the chosen method and runner-up from the spec's `method` field.
2. Run `python scripts/check_environment.py --method METHOD`. It lists the candidate frameworks, the entry point for each, the installed version and whether the running Python fits. Exit code 1 means nothing usable is installed; install the first choice with the printed command.
3. Read `references/framework-map.md` for the entry points in the checked version. When the installed major version differs, read the package changelog before trusting any entry point.
4. Prefer the first choice unless existing code already uses an alternative. Do not mix two libraries for one model.
5. If PhysicsNeMo is chosen, hand over to NVIDIA's `physicsnemo-discover` skill for models, examples and recipes, as described in the map. Verification stays with this pack.
6. Write the framework and version into the spec's `method.framework` field and into the experiment config.
7. Write the audit adapter from `run-physics-audit` around the model as soon as it predicts anything, before tuning.

## Required Evidence

- The environment report for the chosen method.
- The framework, version and entry point written into the spec and the experiment config.
- The hand-over, if any, and what stayed with this pack.

## Stop Conditions

Stop when no candidate supports the running Python, or when the only usable library lacks the method's core component; pick another method with `choose-physics-ai-method` instead of forcing it.
